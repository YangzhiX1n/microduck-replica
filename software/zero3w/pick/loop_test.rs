
// Isolated RecoveryIo from control.69. No hardware, ports or live daemon.
#[tokio::test]
#[ignore = "requires ONNX Runtime and zero3w policies"]
async fn zero3w_pick_full_loop() {
    use duck_control::model::{MOUTH_INDEX, mouth_target};
    let emotions = tempfile::tempdir().unwrap();
    let mut params = Params::default();
    params.bus.protocol = params::BusProtocol::Feetech;
    let path = |k| Some(PathBuf::from(std::env::var_os(k).unwrap()));
    params.policy.walk = path("ZERO3W_WALK");
    params.policy.stand = path("ZERO3W_STAND");
    params.policy.ground_pick = path("ZERO3W_PICK");
    params.policy.sitstand = Some("none".into());
    params.policy.kick_left = Some("none".into());
    params.policy.kick_right = Some("none".into());
    params.policy.roulade = Some("none".into());
    params.safety.limp_fall = false;
    params.audio.enabled = false;
    params.audio.greet = false;
    params.emotions.dir = emotions.path().to_owned();
    let state = Arc::new(RobotState::new(
        &params,
        Path::new("/tmp/unused-robotd.toml"),
        false,
        false,
    ));
    let intents = Arc::new(Intents::new());
    let trace = Arc::new(Mutex::new(Trace::default()));
    let io = RecoveryIo {
        sensors: Sensors {
            positions: duck_control::deployment::home(),
            ..Sensors::default()
        },
        dropping: Arc::new(AtomicBool::new(false)),
        fail_write: Arc::new(AtomicBool::new(false)),
        trace: trace.clone(),
        missing: 0,
    };
    let task = tokio::spawn(control_loop(
        io,
        state.clone(),
        intents.clone(),
        params,
        PathBuf::from("/tmp/unused-robotd.toml"),
        Duration::from_millis(20),
        Arc::new(|| {}),
    ));
    until(|| state.ticks.load(Ordering::Relaxed) > 2).await;
    assert!(
        state.policy_error.load_full().is_none(),
        "real ONNX policy must load: {:?}",
        state.policy_error.load_full()
    );
    intents.request_init();
    until(|| state.home_start.load_full().is_some_and(|r| r.ready)).await;
    intents.set_enabled(true);
    let driving_from = state.ticks.load(Ordering::Relaxed);
    until(|| state.ticks.load(Ordering::Relaxed) > driving_from + 20).await;
    let closed = mouth_target(0.0);
    let beak = |trace: &Trace| trace.writes.last().map(|(_, p)| p[MOUTH_INDEX]);
    assert!(
        beak(&trace.lock().unwrap()).is_some_and(|b| (b - closed).abs() < 0.05),
        "beak shut before ground pick: {:?}",
        beak(&trace.lock().unwrap())
    );
    let begin = trace.lock().unwrap().writes.len();
    let played: proto::IntentResult = dispatch(
        &state,
        &intents,
        proto::Id::Number(1),
        &proto::Call::RobotDo(proto::DoParams {
            skill: "ground_pick".into(),
        }),
    )
    .result_as()
    .unwrap();
    assert!(played.accepted, "{played:?}");
    let open = mouth_target(0.75);
    until(|| {
        intents.set_mouth(0.0); // padd's repeated zero command must not mask the skill
        trace.lock().unwrap().writes.len() >= begin + 162
    }).await;
    let actual: Vec<_> = trace.lock().unwrap().writes[begin..].iter()
        .map(|(_,p)| p[MOUTH_INDEX]).collect();
    let start = actual.iter().position(|v| *v > closed+1e-6).expect("no mouth opening");
    let peak = actual.iter().copied().fold(closed, f64::max);
    println!("Fake Feetech writes={} first_open={} peak_deg={:.3} end_deg={:.3}",
             actual.len(), start, peak.to_degrees(), actual.last().unwrap().to_degrees());
    assert!((peak-open).abs() < 1e-5);
    assert!(actual[start+15..start+88].iter().all(|v| (v-open).abs()<1e-5));
    assert!(actual[start+100..].iter().all(|v| (v-closed).abs()<1e-5));
    intents.set_mouth(0.20);
    until(|| beak(&trace.lock().unwrap()).is_some_and(|b| (b-mouth_target(0.2)).abs()<1e-5)).await;
    intents.set_mouth(0.0);
    until(|| beak(&trace.lock().unwrap()).is_some_and(|b| (b-closed).abs()<1e-5)).await;
    state.shutdown.store(true, Ordering::Relaxed);
    task.await.unwrap();
}
