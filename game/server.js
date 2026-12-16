const express = require('express');
const http = require('http');
const WebSocket = require('ws');
const path = require('path');

const app = express();
const server = http.createServer(app);
const wss = new WebSocket.Server({ server });

app.use(express.static(path.join(__dirname, 'public')));
app.get('/health', (_req, res) => res.json({ status: 'ok', lobby: 'alibamunation' }));

wss.on('connection', (ws) => {
  ws.send(JSON.stringify({ type: 'welcome', online: wss.clients.size }));
  ws.on('message', (msg) => {
    for (const client of wss.clients) {
      if (client.readyState === WebSocket.OPEN) {
        client.send(msg.toString());
      }
    }
  });
});

server.listen(3000, '0.0.0.0', () => console.log('Alibamu Nation Lobby listening on :3000'));
