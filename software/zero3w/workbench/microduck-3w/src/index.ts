// AGH 5 local-source plugin. Both call paths are pure, with no device or file access.
import {type Context, defineAgnesPlugin, defineTool, toolError} from '@agnes/plugin-runtime'
import {type Static, Type} from '@sinclair/typebox'

const inputSchema = Type.Object({
  goal: Type.Union([Type.Literal('locate'), Type.Literal('pickup')]),
  target: Type.Union([Type.Literal('paper'), Type.Literal('ball'), Type.Literal('bottle')]),
  visible: Type.Boolean(),
  snapshot: Type.Union([Type.Literal('fixture'), Type.Literal('archive'), Type.Literal('incomplete')])
}, {additionalProperties: false})
const outputSchema = Type.Object({
  simulation: Type.Literal(true), executed: Type.Literal(false),
  summary: Type.String(), steps: Type.Array(Type.String(), {maxItems: 5}),
  limitation: Type.String()
}, {additionalProperties: false})

// The standalone preview embeds only this pure function, never the SDK imports.
function preview(input: Static<typeof inputSchema>): Static<typeof outputSchema> {
  if (!input || Object.keys(input).sort().join(',') !== 'goal,snapshot,target,visible'
    || !['locate', 'pickup'].includes(input.goal) || typeof input.visible !== 'boolean'
    || !['paper', 'ball', 'bottle'].includes(input.target)
    || !['fixture', 'archive', 'incomplete'].includes(input.snapshot)) throw new Error('Invalid preview')
  const label = {paper:'纸团', ball:'小球', bottle:'水瓶'}[input.target]
  const direction = {paper:'左侧', ball:'右侧', bottle:'中间'}[input.target]
  const source = input.snapshot === 'fixture' ? '读取 Studio 测试快照'
    : input.snapshot === 'archive' ? '读取本地历史快照' : '快照有缺项或异常，需核对设备'
  const steps = [source]
  if (!input.visible) {
    steps.push('示例中未找到' + label, '停止规划，等待新的观测')
    return {simulation: true, executed: false, summary: '目标丢失，暂停任务', steps,
      limitation: '旧检测框已作废，不能凭上一次位置继续靠近。'}
  }
  steps.push('示例画面' + direction + '选中' + label)
  if (input.goal === 'locate') {
    steps.push('返回画面方位，结束预演')
    return {simulation: true, executed: false, summary: label + '位于画面' + direction, steps,
      limitation: '这里只给出示例画面中的方位，无法据此测量距离。'}
  }
  steps.push('核对实际距离与地面位置', '核对可用技能和手柄接管', '人工确认捡取与结果')
  return {simulation: true, executed: false, summary: label + '捡取方案待验证', steps,
    limitation: '尚无实时定位、技能回执或抓取结果。仅凭检测框无法判断嘴能否够到目标。'}
}

export const microduck = defineTool({
  name: 'plugin_microduck_preview',
  description: '用固定示意场景预演小鸭找物或捡取。仅模拟，不连接设备，不提供现场识别结果。没有用户快照时用 fixture。',
  parameters: inputSchema, result: outputSchema,
  meta: {isReadOnly: true, isDestructive: false, isConcurrencySafe: true, isOpenWorld: false,
    replay: 'never', requiresApproval: 'never'},
  async execute(input, ctx) {
    ctx.signal.throwIfAborted()
    try {
      const structured = preview(input)
      return {structured, content: [{type: 'text', text: JSON.stringify(structured)}]}
    } catch {
      return toolError('仅支持指定的预演参数。')
    }
  }
})

export const main = defineAgnesPlugin({
  apply(ctx: Context) {
    ctx.tools.register(microduck)
    ctx.services.register({
      name: 'microduck.preview', kind: 'query', scope: 'profile',
      inputSchema: JSON.parse(JSON.stringify(inputSchema)),
      outputSchema: JSON.parse(JSON.stringify(outputSchema)),
      timeoutMs: 3000, maxResultBytes: 4096,
      async handler(input, context) {
        context.signal.throwIfAborted()
        return preview(input as Static<typeof inputSchema>)
      }
    })
  }
})
