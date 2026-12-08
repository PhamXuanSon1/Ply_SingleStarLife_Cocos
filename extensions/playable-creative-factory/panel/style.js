'use strict';
/* CSS dùng chung cho panel Creative Factory và Creative Board (tông tối hợp với editor Cocos). */
module.exports = `
:host, .cf { --bg: #1b1d21; --panel: #23262c; --panel2: #2a2e35; --line: #343944; --text: #e6e8ec; --muted: #8b93a3; --weak: #5d6575;
  --blue: #4f8cff; --blue2: #2f6fe8; --green: #2fbf71; --red: #ef5350; --amber: #f2a93b; --violet: #a77bff; --radius: 10px; }
.cf { box-sizing: border-box; height: 100%; overflow-y: auto; background: var(--bg); color: var(--text); font-size: 12px; font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
.cf * { box-sizing: border-box; }
.cf-muted { color: var(--muted); }
.cf-weak { color: var(--weak); }
.cf-small { font-size: 11px; }
.cf-hidden { display: none !important; }
.cf-row { display: flex; gap: 6px; align-items: center; }
.cf-row > .grow { flex: 1; min-width: 0; }
.cf-card { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 12px; display: flex; flex-direction: column; gap: 8px; }
.cf-card h3 { margin: 0; font-size: 12.5px; display: flex; align-items: center; gap: 8px; }
.cf-card h3 .n { width: 20px; height: 20px; border-radius: 50%; background: var(--blue2); color: #fff; font-size: 11px; display: inline-flex; align-items: center; justify-content: center; flex: none; }
.cf-card h3 .cf-muted { font-weight: normal; }
.cf input, .cf select, .cf textarea { background: var(--bg); color: var(--text); border: 1px solid var(--line); border-radius: 6px; padding: 5px 8px; font-size: 12px; font-family: inherit; outline: none; }
.cf input, .cf select { height: 28px; }
.cf input:focus, .cf select:focus, .cf textarea:focus { border-color: var(--blue); box-shadow: 0 0 0 2px rgba(79,140,255,.18); }
.cf input.drop { border-color: var(--blue); background: rgba(79,140,255,.08); }
.cf textarea { resize: vertical; line-height: 1.5; }
.cf label { color: var(--muted); font-size: 11px; }
.cf button { font-family: inherit; font-size: 12px; height: 28px; padding: 0 12px; border-radius: 6px; border: 1px solid var(--line); background: var(--panel2); color: var(--text); cursor: pointer; white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; transition: background .12s, border-color .12s, transform .05s; }
.cf button:hover:not(:disabled) { background: #333844; border-color: #465063; }
.cf button:active:not(:disabled) { transform: translateY(1px); }
.cf button:disabled { opacity: .45; cursor: not-allowed; }
.cf button.primary { background: var(--blue2); border-color: var(--blue2); color: #fff; font-weight: 600; }
.cf button.primary:hover:not(:disabled) { background: var(--blue); border-color: var(--blue); }
.cf button.ok { background: rgba(47,191,113,.14); border-color: rgba(47,191,113,.45); color: #7fe0a9; }
.cf button.ok:hover:not(:disabled) { background: rgba(47,191,113,.26); }
.cf button.bad { background: rgba(239,83,80,.12); border-color: rgba(239,83,80,.4); color: #ff9c9a; }
.cf button.bad:hover:not(:disabled) { background: rgba(239,83,80,.24); }
.cf button.ghost { background: transparent; }
.cf button.big { height: 36px; font-size: 13px; padding: 0 18px; }
.cf button.icon { width: 28px; padding: 0; justify-content: center; }
.cf .seg { display: inline-flex; border: 1px solid var(--line); border-radius: 7px; overflow: hidden; }
.cf .seg button { border: none; border-radius: 0; background: transparent; color: var(--muted); }
.cf .seg button.on { background: var(--blue2); color: #fff; }
.cf .chips { display: flex; flex-wrap: wrap; gap: 5px; }
.cf .chip { height: 24px; padding: 0 9px; border-radius: 12px; font-size: 11px; border: 1px dashed #47506a; background: transparent; color: #b9c3d6; }
.cf .chip:hover:not(:disabled) { border-style: solid; border-color: var(--blue); color: #fff; background: rgba(79,140,255,.12); }
.cf .pill { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: 10px; font-size: 10.5px; background: var(--panel2); color: var(--muted); border: 1px solid var(--line); white-space: nowrap; }
.cf .pill.pending { color: #ffd08a; border-color: rgba(242,169,59,.4); background: rgba(242,169,59,.1); }
.cf .pill.approved { color: #84e6ae; border-color: rgba(47,191,113,.4); background: rgba(47,191,113,.12); }
.cf .pill.rejected { color: #ff9f9d; border-color: rgba(239,83,80,.4); background: rgba(239,83,80,.1); }
.cf .pill.error { color: #ffb37a; border-color: rgba(255,140,60,.45); background: rgba(255,120,40,.12); }
.cf .pill.info { color: #b8a2ff; border-color: rgba(167,123,255,.4); background: rgba(167,123,255,.1); }
.cf .stat { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; align-items: center; }
.cf .stat b { font-weight: 600; }
.cf .ok-t { color: #7fe0a9; } .cf .bad-t { color: #ff8a87; } .cf .warn-t { color: #ffc56b; }
.cf .bar { position: relative; height: 22px; background: var(--bg); border: 1px solid var(--line); border-radius: 11px; overflow: hidden; }
.cf .bar .fill { position: absolute; left: 0; top: 0; bottom: 0; width: 0; background: linear-gradient(90deg, #2f6fe8, #2fbf71); transition: width .4s; }
.cf .bar span { position: absolute; inset: 0; text-align: center; line-height: 20px; font-weight: 700; font-size: 11px; color: #fff; text-shadow: 0 1px 2px #000; }
.cf .steps { display: flex; flex-wrap: wrap; gap: 4px; }
.cf .steps span { padding: 2px 8px; border-radius: 10px; font-size: 10.5px; background: var(--panel2); color: var(--weak); }
.cf .steps span.done { background: rgba(47,191,113,.16); color: #84e6ae; }
.cf .steps span.cur { background: rgba(79,140,255,.2); color: #cfe0ff; box-shadow: inset 0 0 0 1px rgba(79,140,255,.5); }
.cf .warn { color: #ffc56b; white-space: pre-wrap; }
.cf .err { color: #ff8a87; white-space: pre-wrap; }
.cf .warn:empty, .cf .err:empty { display: none; }
.cf pre.log { max-height: 300px; min-height: 100px; overflow: auto; white-space: pre-wrap; word-break: break-all; font-size: 10.5px; line-height: 1.5; background: #15171a; border: 1px solid var(--line); padding: 8px; border-radius: 8px; margin: 0; font-family: ui-monospace, Consolas, monospace; }
.cf details > summary { cursor: pointer; font-weight: 600; list-style: none; display: flex; align-items: center; gap: 6px; }
.cf details > summary::before { content: '▸'; color: var(--muted); transition: transform .15s; }
.cf details[open] > summary::before { transform: rotate(90deg); }
.cf .md table { border-collapse: collapse; margin: 4px 0; font-size: 11px; }
.cf .md td, .cf .md th { border: 1px solid var(--line); padding: 3px 6px; vertical-align: top; }
.cf .md p { margin: 3px 0; } .cf .md ul { margin: 2px 0; padding-left: 16px; }
.cf .md:empty { display: none; }
.cf .env div { padding: 2px 0; }
.cf .env .ok::before { content: '● '; color: var(--green); }
.cf .env .no::before { content: '● '; color: var(--red); }
.cf .env .opt::before { content: '● '; color: var(--amber); }
.cf .scroll-x { overflow-x: auto; }
`;
