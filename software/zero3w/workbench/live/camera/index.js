// ZERO 3W Studio 2026.12.9 transport. The only backend is the same-origin media bridge.
import {CameraLink} from './camera-link.js';

const simulated = meta => meta?.source === 'test' || meta?.test === true ||
  (meta?.simulated != null && ![false, 'false', 0, '0'].includes(meta.simulated));

function unavailable(info) {
  if (simulated(info)) return '测试画面不用于实机预览。';
  if (info?.power === 'off') return '摄像头已关闭，请在 Studio 中检查。';
  if (info?.power === 'absent') return 'Studio 未发现摄像头。';
  if (info?.power !== 'on' || info?.source !== 'camera') return '无法确认摄像头配置。';
  if (info?.service_state !== 'online') return '摄像头服务尚未在线。';
  return null;
}

// Require actual new video frames. A moving playback clock and a connected socket
// alone do not establish video availability. Keep the native 10 s watchdog.
class PreviewLink extends CameraLink {
  update(patch) {
    if (patch.producer && simulated(patch.producer)) {
      // CameraLink updates producer before sending startSession. Closing now
      // prevents that send and invalidates any queued callbacks.
      this.simulated = true;
      this.fail('视频服务标记为模拟设备，已停止预览。');
      return;
    }
    if (patch.state === 'receiving') this.beginFrames();
    super.update(patch);
  }

  beginFrames() {
    this.cancelFrames();
    this.drawn = 0;
    this.published = 0;
    this.baseline = this.decodedCount();
    if (typeof this.video.requestVideoFrameCallback !== 'function') return;
    const generation = this.generation;
    const take = () => {
      if (!this.current(generation) || this.take !== take) return;
      this.drawn++;
      this.lastFrameAt = this.now();
      if (!this.published) this.samplePlayback();
      if (this.take === take) this.frameRequest = this.video.requestVideoFrameCallback(take);
    };
    this.take = take;
    this.frameRequest = this.video.requestVideoFrameCallback(take);
  }

  decodedCount() {
    const q = this.video.getVideoPlaybackQuality?.();
    if (!q || !Number.isSafeInteger(q.totalVideoFrames)) return 0;
    return Math.max(0, q.totalVideoFrames - (q.droppedVideoFrames || 0));
  }

  samplePlayback() {
    const video = this.video;
    if (!this.hasTrack || video.paused || !video.videoWidth || !video.videoHeight) return;
    if (!this.take) {
      const n = this.decodedCount();
      if (n < this.baseline) this.baseline = 0;
      this.drawn = n - this.baseline;
    }
    if (this.drawn <= this.published) return;
    if (!this.take) this.lastFrameAt = this.now();
    this.published = this.drawn;
    this.update({state:'playing', width:video.videoWidth, height:video.videoHeight, frames:this.drawn});
  }

  cancelFrames() {
    this.take = null;
    if (this.frameRequest != null) this.video.cancelVideoFrameCallback?.(this.frameRequest);
    this.frameRequest = null;
  }

  stop(state) {
    this.cancelFrames();
    super.stop(state);
  }
}

export function createCamera({video, onState=()=>{}, path='/media-ws', ...options}) {
  if (!video || path !== '/media-ws') throw new TypeError('需要视频元素与本机摄像头信令路径。');
  let disposed = false, starting = false, rotate = 0;
  video.muted = true;
  video.playsInline = true;
  const box = video.parentElement;
  function fit() {
    if (!box || !video.style) return;
    const sideways = rotate === 90 || rotate === 270;
    Object.assign(video.style, {
      position:'absolute', left:'50%', top:'50%', objectFit:'contain',
      width:sideways ? box.clientHeight+'px' : '100%',
      height:sideways ? box.clientWidth+'px' : '100%',
      transform:'translate(-50%, -50%) rotate('+rotate+'deg)'
    });
  }
  const observer = box && globalThis.ResizeObserver ? new ResizeObserver(fit) : null;
  function publish(s) {
    if (disposed || (starting && s.state==='stopped') || (s.state==='error' && !s.error)) return;
    if (['stopped','error'].includes(s.state)) observer?.disconnect();
    if (s.state==='connecting') observer?.observe(box);
    rotate = s.metadata?.rotate ?? 0;
    fit();
    const sideways = rotate === 90 || rotate === 270;
    const error = s.error?.startsWith('摄像头协商失败') || s.error?.startsWith('摄像头连接失败')
      ? '视频协商失败，请重新连接。' : s.error;
    const p = s.producer;
    onState({
      state:s.state, error, width:s.width, height:s.height, frames:s.frames,
      displayWidth:sideways?s.height:s.width, displayHeight:sideways?s.width:s.height,
      metadata:s.metadata && {...s.metadata}, simulated:link.simulated, verified:false,
      producer:p && {api_version:String(p.api_version), release:/^[A-Za-z0-9._+-]{1,96}$/.test(p.release)?p.release:null}
    });
  }
  const link = new PreviewLink({...options, video, onState:publish});
  return {
    start(info) {
      if (disposed) return;
      starting = true;
      try {
        link.simulated = simulated(info);
        const reason = unavailable(info);
        if (reason) link.fail(reason);
        else link.startProxy(path);
      } finally {
        starting = false;
      }
    },
    stop() {
      if (disposed) return;
      link.simulated = false;
      link.stop();
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      observer?.disconnect();
      link.stop();
    }
  };
}
