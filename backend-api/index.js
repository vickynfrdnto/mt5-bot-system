// backend-api/index.js
const express = require('express');
const os = require('os');
const bodyParser = require('body-parser');
const cors = require('cors');
const diskusage = require('diskusage');
const path = require('path');
const fs = require('fs');
const { exec } = require('child_process');
const fetch = require('node-fetch');

// Config file
const configFile = path.join(__dirname, "bot_config.json");

// === Path file untuk simpan IP VPN valid ===
const vpnIPFile = path.join(__dirname, 'vpn_ips.json');
if (!fs.existsSync(vpnIPFile)) fs.writeFileSync(vpnIPFile, JSON.stringify([], null, 2));

// Load/Save VPN IPs
function loadVPNIPs() { try { return JSON.parse(fs.readFileSync(vpnIPFile, 'utf-8')); } catch { return []; } }
function saveVPNIP(ip) {
  const ips = loadVPNIPs();
  if (!ips.includes(ip)) {
    ips.push(ip);
    fs.writeFileSync(vpnIPFile, JSON.stringify(ips, null, 2));
    console.log(`💾 IP VPN disimpan: ${ip}`);
  }
}

// Get public IP
async function getPublicIP() {
  try { const res = await fetch('https://api.ipify.org?format=json'); const data = await res.json(); return data.ip; } catch { return null; }
}

// Check VPN adapter Windows
function checkVPNAdapterWindows() {
  return new Promise(resolve => {
    const cmd = `powershell -Command "Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and $_.Name -like '*VPN*' } | Select-Object -ExpandProperty Name"`;
    exec(cmd, (error, stdout, stderr) => {
      if (error || stderr) resolve(false);
      else resolve(stdout.trim().split('\n').filter(Boolean).length > 0);
    });
  });
}

// Save/Load Bot Config
function saveConfig(cfg) { try { fs.writeFileSync(configFile, JSON.stringify(cfg, null, 2)); console.log("💾 Bot config saved:", cfg); } catch (err) { console.error("❌ Failed to save config:", err); } }
function loadConfig() { try { return JSON.parse(fs.readFileSync(configFile, "utf-8")); } catch { return {}; } }

// VPN Status
async function getVPNStatusRealWindows() {
  const adapterActive = await checkVPNAdapterWindows();
  const publicIP = await getPublicIP();
  const savedIPs = loadVPNIPs();

  if (!adapterActive) return { vps_region: 'No VPN Adapter', vps_status: 'Disconnected', public_ip: publicIP };

  if (publicIP) {
    if (savedIPs.length === 0) { saveVPNIP(publicIP); return { vps_region: `VPN IP ${publicIP}`, vps_status: 'Connected (New IP Saved)', public_ip: publicIP }; }
    if (savedIPs.includes(publicIP)) return { vps_region: `VPN IP ${publicIP}`, vps_status: 'Connected', public_ip: publicIP };
    return { vps_region: `Unknown VPN IP ${publicIP}`, vps_status: 'Connected (Unverified)', public_ip: publicIP };
  }

  return { vps_region: 'VPN Adapter Active', vps_status: 'Connected (No IP Detected)', public_ip: null };
}

// Routes
const parameterRoutes = require("./routes/parameterRoutes");
const reportRoutes = require("./routes/reportRoutes");
const botRoutes = require("./routes/botRoutes");
const botStatusRoutes = require("./routes/botStatus");

const app = express();
const PORT = process.env.PORT || 3000;

app.use(cors());
app.use(bodyParser.json());
app.use(express.json());

// Root
app.get("/", (req, res) => res.send("🚀 API is running!"));
app.get("/api/config", (req, res) => res.json(loadConfig()));

// Routes
app.use("/api/parameters", parameterRoutes);
app.use("/api/report", reportRoutes);
app.use("/api/bot", botRoutes);
app.use("/api/bot-status", botStatusRoutes);

// SSE clients
const clients = new Set();
let lastAccount = null;
let lastPositions = null;
let lastReports = [];
let lastBotStatus = {};      // from Python bot
let lastSystemStatus = {};   // system metrics

async function getDiskUsage() {
  try { const rootPath = process.platform === 'win32' ? 'c:' : '/'; const info = await diskusage.check(rootPath); return Math.round(((info.total - info.free)/info.total)*100); } catch { return 0; }
}
function getOSInfo() { return { os: `${os.type()} ${os.release()}`, os_status: 'Stable' }; }
function getMT5Status() { return { account: lastAccount?.account || 'Unknown', connected: !!lastAccount }; }
function getAIStatus() { return { ai_status: lastBotStatus?.ai_status || 'Unknown', ai_running: lastBotStatus?.ai_running || false, last_action: lastBotStatus?.last_action || null, profit: lastBotStatus?.profit || 0 }; }
async function getSystemResources() { const cpu_usage = process.platform === 'win32' ? 0 : Math.min(100, Math.round(os.loadavg()[0]*10)); const totalMem = os.totalmem(); const freeMem = os.freemem(); const memory_usage = Math.round(((totalMem-freeMem)/totalMem)*100); const disk_usage = await getDiskUsage(); return { cpu_usage, memory_usage, disk_usage }; }
async function getSystemStatus() { return { ...await getVPNStatusRealWindows(), ...getOSInfo(), ...getMT5Status(), ...getAIStatus(), ...(await getSystemResources()) }; }

// SSE stream
app.get('/api/stream', async (req, res) => {
  res.set({ 'Content-Type':'text/event-stream', 'Cache-Control':'no-cache', Connection:'keep-alive' });
  res.flushHeaders?.();
  const id = Date.now();
  clients.add(res);

  const send = (event,data) => { try { res.write(`event: ${event}\n`); res.write(`data: ${JSON.stringify(data)}\n\n`); } catch { clients.delete(res); } };
  send('connected',{ message:'connected', id });

  const interval = setInterval(async()=>{
    lastSystemStatus = await getSystemStatus();
    send('bot-status', { ...lastBotStatus, ...lastSystemStatus });
  },5000);

  req.on('close', ()=>{ clearInterval(interval); clients.delete(res); });
});

// Update endpoints
app.post('/api/account',(req,res)=>{ lastAccount=req.body; broadcast('account',lastAccount); res.status(200).json({ message:"Account info synced" }); });
app.post('/api/positions',(req,res)=>{ lastPositions=req.body; broadcast('positions',lastPositions); res.status(200).json({ message:"Positions synced" }); });
app.post('/api/report',(req,res)=>{ lastReports.push(req.body); if(lastReports.length>1000) lastReports.shift(); broadcast('report',req.body); res.status(200).json({ message:"Report received" }); });
app.post('/api/bot-status',(req,res)=>{ lastBotStatus=req.body; broadcast('bot-status',{ ...lastBotStatus, ...lastSystemStatus }); res.status(200).json({ message:'Status received' }); });
app.post('/api/refresh',(req,res)=>{ broadcast('refresh',{ at: new Date().toISOString() }); res.status(200).json({ message:'Refreshed' }); });

app.post("/api/bot", async(req,res)=>{
  const cfg=req.body;
  saveConfig(cfg);

  if (cfg.enabled && cfg.startNow) {
    try {
      console.log("⚡ Sending start signal to Python bot...");
      await fetch("http://localhost:5000/start-trade", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cfg),
      });
      console.log("✅ Python bot notified to start trade.");
    } catch (err) {
      console.error("❌ Failed to contact Python bot:", err);
    }
  }
  res.json({ ok:true });
});

// Read endpoints
app.get('/api/account',(req,res)=>res.json(lastAccount||{}));
app.get('/api/positions',(req,res)=>res.json(lastPositions||[]));
app.get('/api/report',(req,res)=>res.json(lastReports||[]));
app.get('/api/bot-status', async(req,res)=>{
  res.json({ ...lastBotStatus, ...await getSystemStatus() }); // gabungkan bot + system tanpa overwrite
});

function broadcast(event, payload) {
  for (const client of Array.from(clients)) {
    try {
      client.write(`event: ${event}\n`);
      client.write(`data: ${JSON.stringify(payload)}\n\n`);
    } catch {
      clients.delete(client);
    }
  }
}

app.listen(PORT, () => {
  console.log(`🚀 Backend API running at http://localhost:${PORT}`);
});