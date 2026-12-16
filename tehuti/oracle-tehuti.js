(function () {
  "use strict";

  const DECK_URL = "/oracle-deck.json";
  let cachedDeck = null;

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function parseBirthdate(raw) {
    const clean = String(raw || "").trim();
    if (!clean) return null;
    if (/^\d{4}-\d{2}-\d{2}$/.test(clean)) {
      const [y, m, d] = clean.split("-").map(Number);
      return { year: y, month: m, day: d, iso: clean };
    }
    const slash = clean.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    if (slash) {
      const m = Number(slash[1]);
      const d = Number(slash[2]);
      const y = Number(slash[3]);
      return {
        year: y,
        month: m,
        day: d,
        iso: `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`
      };
    }
    return null;
  }

  function calculateNatalSphere(birth) {
    const digits = `${birth.year}${String(birth.month).padStart(2, "0")}${String(birth.day).padStart(2, "0")}`
      .split("")
      .map(Number);
    const sum = digits.reduce((acc, n) => acc + n, 0);
    return sum % 11;
  }

  function hashSeed(str) {
    let h = 2166136261 >>> 0;
    for (let i = 0; i < str.length; i++) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h >>> 0;
  }

  function getTodayIso() {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
  }

  function suitKey(suit) {
    const s = String(suit || "").toLowerCase();
    if (s.includes("success")) return "Success";
    if (s.includes("failure")) return "Failure";
    return "Timing";
  }

  async function loadDeck() {
    if (cachedDeck) return cachedDeck;
    const res = await fetch(DECK_URL, { cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status} loading ${DECK_URL}`);
    cachedDeck = await res.json();
    return cachedDeck;
  }

  function renderReading(container, birth, todayIso, significator, card1, card2, comboRule) {
    container.innerHTML = `
      <div style="margin-top:1.5rem;padding:1.5rem;border:1px solid rgba(212,175,55,0.45);border-radius:6px;background:rgba(16,9,26,0.92);text-align:left;">
        <div style="font-size:0.74rem;letter-spacing:0.16em;text-transform:uppercase;color:#d4af37;margin-bottom:0.35rem;">
          DAILY METU NETER ALIGNMENT · ${escapeHtml(todayIso)} · NATAL SEED ${escapeHtml(birth.iso)}
        </div>
        <h3 style="color:#f3d98b;font-size:1.25rem;margin-bottom:0.45rem;">
          Natal Significator: Sphere ${escapeHtml(significator.sphere)} · ${escapeHtml(significator.neter)} (${escapeHtml(significator.title)})
        </h3>
        <p style="color:#d4af37;font-style:italic;font-size:0.9rem;margin-bottom:0.55rem;">
          “${escapeHtml(significator.hekau)}”
        </p>
        <p style="color:#b8acc7;font-size:0.88rem;margin-bottom:1.25rem;">
          ${escapeHtml(significator.natal_baseline)}
        </p>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1rem;margin-bottom:1.15rem;">
          <div style="padding:1rem;border:1px solid rgba(212,175,55,0.28);border-radius:4px;background:rgba(8,4,12,0.75);">
            <div style="font-size:0.72rem;letter-spacing:0.14em;text-transform:uppercase;color:#d4af37;">
              METUT I · ${escapeHtml(card1.code)} · ${escapeHtml(card1.suit)}
            </div>
            <div style="font-size:1.05rem;font-weight:700;color:#f7f4fb;margin:0.35rem 0;">
              ${escapeHtml(card1.name)} (${escapeHtml(card1.neter)})
            </div>
            <p style="font-size:0.85rem;color:#b8acc7;margin-bottom:0.45rem;">${escapeHtml(card1.condition)}</p>
            <p style="font-size:0.85rem;color:#f3d98b;"><strong>Directive:</strong> ${escapeHtml(card1.directive)}</p>
          </div>

          <div style="padding:1rem;border:1px solid rgba(212,175,55,0.28);border-radius:4px;background:rgba(8,4,12,0.75);">
            <div style="font-size:0.72rem;letter-spacing:0.14em;text-transform:uppercase;color:#d4af37;">
              METUT II · ${escapeHtml(card2.code)} · ${escapeHtml(card2.suit)}
            </div>
            <div style="font-size:1.05rem;font-weight:700;color:#f7f4fb;margin:0.35rem 0;">
              ${escapeHtml(card2.name)} (${escapeHtml(card2.neter)})
            </div>
            <p style="font-size:0.85rem;color:#b8acc7;margin-bottom:0.45rem;">${escapeHtml(card2.condition)}</p>
            <p style="font-size:0.85rem;color:#f3d98b;"><strong>Directive:</strong> ${escapeHtml(card2.directive)}</p>
          </div>
        </div>

        <div style="padding:0.95rem 1.1rem;border-left:3px solid #d4af37;background:rgba(212,175,55,0.08);font-size:0.88rem;color:#f7f4fb;">
          <strong style="color:#f3d98b;">Combined Metutu Synthesis (${escapeHtml(suitKey(card1.suit))} + ${escapeHtml(suitKey(card2.suit))}):</strong>
          ${escapeHtml(comboRule)}
        </div>
      </div>
    `;
  }

  function initOracle() {
    const birthInput = document.getElementById("oracleBirthdate");
    const drawBtn = document.getElementById("oracleDrawBtn");
    const output = document.getElementById("oracleReadingOutput");

    if (!birthInput || !drawBtn || !output) return;
    if (drawBtn.dataset.oracleBound === "1") return;
    drawBtn.dataset.oracleBound = "1";

    drawBtn.addEventListener("click", async function () {
      const birth = parseBirthdate(birthInput.value);
      if (!birth) {
        output.innerHTML = `<p style="margin-top:1rem;color:#f87171;font-size:0.88rem;">Enter a valid birth date first to lock your Natal Significator.</p>`;
        return;
      }

      drawBtn.disabled = true;
      const origLabel = drawBtn.textContent;
      drawBtn.textContent = "ALIGNING METU NETER...";

      try {
        const deck = await loadDeck();
        const sphere = calculateNatalSphere(birth);
        const significator =
          (deck.significators_paut_neteru || []).find((s) => Number(s.sphere) === sphere) ||
          deck.significators_paut_neteru[0];

        const cards = deck.metutu_70 || [];
        const todayIso = getTodayIso();
        const seed1 = hashSeed(`${birth.iso}|${todayIso}|METUT_1`);
        const idx1 = seed1 % cards.length;
        let idx2 = hashSeed(`${birth.iso}|${todayIso}|METUT_2`) % cards.length;
        if (idx2 === idx1 && cards.length > 1) idx2 = (idx1 + 1) % cards.length;

        const card1 = cards[idx1];
        const card2 = cards[idx2];
        const comboKey = `${suitKey(card1.suit)} + ${suitKey(card2.suit)}`;
        const comboRule =
          (deck.combination_rules && deck.combination_rules[comboKey]) ||
          "Align your directive with your Natal Significator Hekau.";

        renderReading(output, birth, todayIso, significator, card1, card2, comboRule);
      } catch (err) {
        output.innerHTML = `<p style="margin-top:1rem;color:#f87171;font-size:0.88rem;">Oracle error: ${escapeHtml(err.message)}</p>`;
      } finally {
        drawBtn.disabled = false;
        drawBtn.textContent = origLabel;
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initOracle);
  } else {
    initOracle();
  }
})();
