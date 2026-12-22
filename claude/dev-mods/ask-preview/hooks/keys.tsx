import type { ClientModule } from "claude-code";

/** Hands the keys of a full pane, which raises no `ui.key`, to the hooks. */
const Keys: ClientModule = (_props, surface) => {
  const { Text } = surface.elements;
  surface.onKey((event) => surface.post({ ...event }));
  return <Text> </Text>;
};

export default Keys;
