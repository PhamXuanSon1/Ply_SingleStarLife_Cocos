// Calls a tool of the Funplay Cocos MCP server of the open editor (extensions/funplay-cocos-mcp-plugin):
//   node tools/mcp.js <tool> [jsonArgs | @file.json | -js <editor|scene> <file.js> | -jsx <editor|scene> <file.js> [argsJson | @args.json]]
// -js runs a script file with the editor's safety checks on; -jsx (reviewed code) switches them off and passes `args`.
// Editor context has `Editor`, `fs`, `args`, top-level await and `return`; scene context has `cc` (the open scene).
// URL: MCP_URL env, else the port of funplay-cocos-mcp.config.json (the plugin writes it; it can change between
// sessions and when several editors are open: then find the port with `netstat -ano` on the editor's PID and probe
// each candidate with a tools/list POST).
const fs = require('fs');
const path = require('path');
let url = process.env.MCP_URL;
if (!url) {
  try {
    const cfg = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'funplay-cocos-mcp.config.json'), 'utf8'));
    url = `http://${cfg.host || '127.0.0.1'}:${cfg.port}/`;
  } catch (e) { url = 'http://127.0.0.1:24640/'; }
}
const [tool, ...rest] = process.argv.slice(2);
if (!tool) { console.log('usage: node tools/mcp.js <tool> [args]  (e.g. node tools/mcp.js execute_javascript -js editor script.js)'); process.exit(1); }
let args = {};
if (rest[0] === '-js' || rest[0] === '-jsx') {
  const extra = rest[3] ? JSON.parse(rest[3].startsWith('@') ? fs.readFileSync(rest[3].slice(1), 'utf8') : rest[3]) : {};
  args = { context: rest[1], code: fs.readFileSync(rest[2], 'utf8'), args: extra };
  if (rest[0] === '-jsx') args.safety_checks = false;
} else if (rest[0]) {
  args = JSON.parse(rest[0].startsWith('@') ? fs.readFileSync(rest[0].slice(1), 'utf8') : rest[0]);
}
(async () => {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-06-18' },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: tool === 'tools/list' ? 'tools/list' : 'tools/call', params: tool === 'tools/list' ? {} : { name: tool, arguments: args } }),
  });
  let text = await res.text();
  if (text.startsWith('event:') || text.includes('\ndata:')) text = text.split('\n').filter((l) => l.startsWith('data:')).map((l) => l.slice(5)).join('');
  let json;
  try { json = JSON.parse(text); } catch (e) { console.log(text); return; }
  if (json.error) { console.log('ERROR', JSON.stringify(json.error, null, 1)); process.exitCode = 1; return; }
  if (tool === 'tools/list') { console.log((json.result.tools || []).map((t) => t.name).join('\n')); return; }
  let shot = 0;
  for (const part of json.result?.content ?? []) {
    if (part.type === 'image' && part.data) {
      const out = path.join(__dirname, `mcp_shot_${shot++}.png`);
      fs.writeFileSync(out, Buffer.from(part.data, 'base64'));
      console.log('IMAGE ' + out);
      continue;
    }
    console.log(part.type === 'text' ? part.text : JSON.stringify(part).slice(0, 300));
  }
  if (json.result?.isError) process.exitCode = 1;
})().catch((e) => { console.error(`FETCH FAILED ${url}: ${e.message} (is the editor open with the Funplay MCP extension enabled?)`); process.exitCode = 1; });
