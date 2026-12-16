export const WIDGET_CSS = `
:host { all: initial; }
* { box-sizing: border-box; font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
.launcher { position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; height: 44px; padding: 0 18px;
  border-radius: 22px; border: 1px solid #111; background: #111; color: #fff; font-size: 14px; font-weight: 500; cursor: pointer;
  box-shadow: 0 2px 8px rgba(0,0,0,.15); }
.launcher:focus-visible, button:focus-visible, textarea:focus-visible { outline: 2px solid #111; outline-offset: 2px; }
.panel { position: fixed; right: 20px; bottom: 76px; z-index: 2147483000; width: 360px; max-width: calc(100vw - 24px);
  height: 520px; max-height: calc(100vh - 100px); background: #fff; color: #111; border: 1px solid #e5e5e5; border-radius: 8px;
  display: flex; flex-direction: column; box-shadow: 0 8px 28px rgba(0,0,0,.12); font-size: 14px; line-height: 1.45; }
.panel[hidden] { display: none; }
header { padding: 12px 14px; border-bottom: 1px solid #e5e5e5; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
header strong { font-size: 14px; }
header span { font-size: 12px; color: #5c5c5c; display: block; }
.icon { background: none; border: none; cursor: pointer; font-size: 16px; color: #5c5c5c; padding: 4px 6px; border-radius: 4px; }
/* The bundle stays ASCII so it renders on host pages without a UTF-8 charset. */
.icon::before { content: "\\2715"; }
.icon:hover { background: #f4f4f4; color: #111; }
.log { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; }
.msg { max-width: 82%; padding: 8px 11px; border-radius: 8px; white-space: pre-wrap; word-wrap: break-word; }
.msg.customer { align-self: flex-end; background: #111; color: #fff; }
.msg.ai, .msg.human { align-self: flex-start; background: #f4f4f4; }
.msg.human { border: 1px solid #111; }
.who { font-size: 11px; color: #8a8a8a; margin-bottom: -6px; }
.who.customer { align-self: flex-end; }
.notice { align-self: center; font-size: 12px; color: #5c5c5c; text-align: center; }
.typing { color: #8a8a8a; }
form { display: flex; gap: 8px; padding: 10px; border-top: 1px solid #e5e5e5; }
textarea { flex: 1; resize: none; height: 38px; max-height: 110px; padding: 9px 10px; border: 1px solid #cfcfcf; border-radius: 6px;
  font-size: 14px; color: #111; background: #fff; }
.send { height: 38px; padding: 0 14px; border-radius: 6px; border: 1px solid #111; background: #111; color: #fff; cursor: pointer; font-size: 14px; }
.send:disabled { opacity: .5; cursor: not-allowed; }
.footer { display: flex; justify-content: space-between; padding: 0 12px 8px; font-size: 11px; color: #8a8a8a; }
.link { background: none; border: none; padding: 0; font-size: 11px; color: #5c5c5c; text-decoration: underline; cursor: pointer; }
`;
