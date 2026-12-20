export type Segment = { text: string; color?: string; href?: string };
export type Line = Segment[];

declare module "claude-code" {
  interface PluginState {
    "statusline-band": { lines: Line[]; isCollapsed: boolean };
  }
}
