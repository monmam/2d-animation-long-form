export function recoverInterruptedState(state) {
  // Work completed before an interruption is durable progress. Leave the whole
  // saved job intact; startup will wait for an explicit "continue" click.
  return state;
}
