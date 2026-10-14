/** Whether a reply's words are an OpenUI program rather than markdown. */
export function isOpenUiProgram(text: string): boolean {
  return /^\s*root\s*=/m.test(text);
}
