import axios from "axios";

const API_URL = "http://localhost:3000/api"; // sesuaikan port backend kamu

// Ambil status bot
export async function getBotStatus() {
  try {
    const res = await fetch(`${API_BASE}/api/bot-status`);
    return await res.json();
  } catch (e) {
    console.error("Failed to fetch bot status:", e);
    return null;
  }
}

export async function getOpenPositions() {
  try {
    const res = await fetch(`${API_BASE}/api/positions`);
    return await res.json();
  } catch (e) {
    console.error("Failed to fetch positions:", e);
    return [];
  }
}

export const startBot = async () => {
  await fetch(`${API_BASE}/bot`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled: true, startNow: true }),
  });
};

export const stopBot = async () => {
  await fetch(`${API_BASE}/bot`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled: false }),
  });
};

// Update status bot (opsional, jika frontend perlu update manual)
export const updateBotStatus = async (status) => {
  try {
    const res = await axios.post(`${API_URL}/bot-status`, status);
    return res.data;
  } catch (err) {
    console.error("Gagal update status bot:", err);
    return null;
  }
};