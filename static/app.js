/**
 * app.js — Frontend logic for Mundial 2026 Dashboard.
 * Handles view switching, API calls, rendering, and Chart.js charts.
 */

// ═══════════════════════════════════════════════════════════════════════════════
// STATE
// ═══════════════════════════════════════════════════════════════════════════════

const state = {
    currentView: 'hoy',
    data: {
        hoy: null,
        picks1x2: null,
        picksTotals: null,
        history: null,
        bank: null,
        equipos: null,
    },
    charts: {},
    refreshInterval: null,
};

// ═══════════════════════════════════════════════════════════════════════════════
// INITIALIZATION
// ═══════════════════════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
    switchView('hoy');
    updateLastRefresh();

    // Auto-refresh every 5 minutes
    state.refreshInterval = setInterval(() => {
        loadCurrentView();
        updateLastRefresh();
    }, 5 * 60 * 1000);
});

function updateLastRefresh() {
    const el = document.getElementById('last-update');
    if (el) {
        const now = new Date();
        el.textContent = `Actualizado: ${now.toLocaleTimeString('es-MX')}`;
    }
}

// ═══════════════════════════════════════════════════════════════════════════════
// VIEW SWITCHING
// ═══════════════════════════════════════════════════════════════════════════════

const VIEW_CONFIG = {
    hoy: { title: 'Partidos de Hoy', subtitle: 'Análisis dual: Ganador + Líneas de Goles' },
    ganador: { title: 'Picks Ganador (1X2)', subtitle: 'Tabla ordenada por valor esperado' },
    lineas: { title: 'Picks Líneas de Goles', subtitle: 'Over/Under por línea, ordenado por EV' },
    historial: { title: 'Historial de Picks', subtitle: 'Resultados y rendimiento histórico' },
    bank: { title: 'Bank & Finanzas', subtitle: 'Balance, ROI y movimientos' },
    equipos: { title: 'Equipos & Ratings', subtitle: 'Estadísticas y ratings del modelo Poisson' },
    config: { title: 'Configuración', subtitle: 'Parámetros del modelo y acciones' },
};

function switchView(viewName) {
    // Hide all views
    document.querySelectorAll('.view-section').forEach(el => el.classList.add('hidden'));

    // Show target view
    const target = document.getElementById(`view-${viewName}`);
    if (target) target.classList.remove('hidden');

    // Update nav buttons
    document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.remove('active'));
    const navBtn = document.getElementById(`nav-${viewName}`);
    if (navBtn) navBtn.classList.add('active');

    // Update header
    const cfg = VIEW_CONFIG[viewName] || {};
    document.getElementById('view-title').textContent = cfg.title || '';
    document.getElementById('view-subtitle').textContent = cfg.subtitle || '';

    state.currentView = viewName;
    loadCurrentView();
}

function loadCurrentView() {
    switch (state.currentView) {
        case 'hoy': loadHoy(); break;
        case 'ganador': loadGanador(); break;
        case 'lineas': loadLineas(); break;
        case 'historial': loadHistorial(); break;
        case 'bank': loadBank(); break;
        case 'equipos': loadEquipos(); break;
    }
    loadBankSidebar();
    loadApiStatus();
}

// ═══════════════════════════════════════════════════════════════════════════════
// API CALLS
// ═══════════════════════════════════════════════════════════════════════════════

async function apiFetch(url, options = {}) {
    showLoading(true);
    try {
        const resp = await fetch(url, options);
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        return await resp.json();
    } catch (err) {
        console.error(`API Error (${url}):`, err);
        showToast(`Error: ${err.message}`, 'error');
        return null;
    } finally {
        showLoading(false);
    }
}

function showLoading(show) {
    const el = document.getElementById('loading-indicator');
    if (el) el.classList.toggle('hidden', !show);
}

// ═══════════════════════════════════════════════════════════════════════════════
// SIDEBAR BANK
// ═══════════════════════════════════════════════════════════════════════════════

async function loadBankSidebar() {
    const data = await apiFetch('/api/bank');
    if (data) {
        document.getElementById('sidebar-bank').textContent = `$${data.balance.toLocaleString('es-MX', { minimumFractionDigits: 2 })}`;
    }
}

async function loadApiStatus() {
    const data = await apiFetch('/api/status');
    if (data) {
        const oddsEl = document.getElementById('status-odds-api');
        const footEl = document.getElementById('status-api-football');
        
        if (oddsEl) {
            const ok = data.odds_api.connected;
            const using_cache = data.odds_api.using_cache;
            const error = data.odds_api.last_error;
            oddsEl.className = `w-2 h-2 rounded-full ${ok ? 'bg-emerald-500' : (using_cache ? 'bg-amber-500' : 'bg-rose-500')}`;
            if (error) oddsEl.title = `Error: ${error} (Usando caché: ${using_cache})`;
            else oddsEl.title = `Conectado (Sync: ${data.odds_api.last_sync || 'N/A'})`;
        }
        if (footEl) {
            const ok = data.api_football.connected;
            const using_cache = data.api_football.using_cache;
            const error = data.api_football.last_error;
            footEl.className = `w-2 h-2 rounded-full ${ok ? 'bg-emerald-500' : (using_cache ? 'bg-amber-500' : 'bg-rose-500')}`;
            if (error) footEl.title = `Error: ${error} (Usando caché: ${using_cache})`;
            else footEl.title = `Conectado (Sync: ${data.api_football.last_sync || 'N/A'})`;
        }
    }
}

// ═══════════════════════════════════════════════════════════════════════════════
// VIEW: HOY
// ═══════════════════════════════════════════════════════════════════════════════

async function loadHoy() {
    const data = await apiFetch('/api/picks/hoy');
    if (!data) return;
    state.data.hoy = data;

    const container = document.getElementById('hoy-matches');
    if (!data.partidos || data.partidos.length === 0) {
        container.innerHTML = `
            <div class="glass-card p-12 text-center">
                <div class="text-4xl mb-4">🏟️</div>
                <p class="text-gray-400 text-lg">No hay partidos pendientes para hoy</p>
                <p class="text-gray-600 text-sm mt-2">Los picks se generarán cuando haya partidos programados</p>
            </div>`;
        return;
    }

    container.innerHTML = data.partidos.map(p => renderMatchCard(p)).join('');
}

function renderMatchCard(match) {
    const pick1x2 = match.pick_1x2 || {};
    const picksTotals = match.picks_totals || [];
    const probs = match.probs_1x2 || {};
    const score = match.marcador_probable || {};
    const muestraFlag = match.muestra_limitada
        ? '<span class="inline-flex items-center gap-1 text-[10px] bg-amber-500/10 text-amber-400 px-2 py-0.5 rounded-full font-medium">⚠️ Muestra limitada</span>'
        : '';

    // Pick label translation
    const pickLabels = { Home: 'Local', Draw: 'Empate', Away: 'Visita' };

    return `
    <div class="match-card glass-card overflow-hidden">
        <!-- Match Header -->
        <div class="bg-gradient-to-r from-brand-900/40 to-brand-800/20 px-6 py-4 border-b border-white/5">
            <div class="flex items-center justify-between">
                <div class="flex items-center gap-4">
                    <div class="text-center">
                        <div class="text-lg font-bold text-white">${match.local}</div>
                    </div>
                    <div class="text-center px-4">
                        <div class="text-xs text-gray-500 uppercase tracking-widest mb-1">${match.grupo || ''}</div>
                        <div class="text-2xl font-black text-brand-400">VS</div>
                        <div class="text-xs text-gray-500 mt-1">${match.fecha || ''}</div>
                    </div>
                    <div class="text-center">
                        <div class="text-lg font-bold text-white">${match.visita}</div>
                    </div>
                </div>
                <div class="text-right">
                    ${muestraFlag}
                    <div class="text-xs text-gray-500 mt-1">
                        λ<sub>H</sub> ${match.lambda_home?.toFixed(2) || '—'} | λ<sub>A</sub> ${match.lambda_away?.toFixed(2) || '—'}
                    </div>
                </div>
            </div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-white/5">
            <!-- BLOQUE A: GANADOR -->
            <div class="p-6">
                <h4 class="text-xs font-bold text-gray-400 uppercase tracking-widest mb-4 flex items-center gap-2">
                    <span class="w-1.5 h-1.5 rounded-full bg-brand-500"></span>
                    Mercado Ganador (1X2)
                </h4>

                <!-- Probabilities bar -->
                <div class="mb-4">
                    <div class="flex justify-between text-xs text-gray-500 mb-1.5">
                        <span>Local ${(probs.Home * 100).toFixed(1)}%</span>
                        <span>Empate ${(probs.Draw * 100).toFixed(1)}%</span>
                        <span>Visita ${(probs.Away * 100).toFixed(1)}%</span>
                    </div>
                    <div class="h-2 rounded-full overflow-hidden flex bg-surface-800">
                        <div class="bg-emerald-500 transition-all" style="width: ${probs.Home * 100}%"></div>
                        <div class="bg-amber-500 transition-all" style="width: ${probs.Draw * 100}%"></div>
                        <div class="bg-rose-500 transition-all" style="width: ${probs.Away * 100}%"></div>
                    </div>
                </div>

                <!-- Score prediction -->
                <div class="flex items-center gap-3 mb-4 p-3 rounded-lg bg-surface-800/50">
                    <span class="text-xs text-gray-500">Marcador probable:</span>
                    <span class="text-lg font-bold font-mono text-white">${score.score || '—'}</span>
                    <span class="text-xs text-gray-600">(${(score.prob * 100).toFixed(1)}%)</span>
                </div>

                <!-- Pick details -->
                <div class="space-y-2 text-sm">
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">Pick recomendado</span>
                        <span class="font-semibold text-white">${pickLabels[pick1x2.pick] || pick1x2.pick || '—'}</span>
                    </div>
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">Prob. real</span>
                        <span class="font-mono">${pick1x2.prob_real ? (pick1x2.prob_real * 100).toFixed(1) + '%' : '—'}</span>
                    </div>
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">Mejor cuota</span>
                        <span class="font-mono font-semibold text-brand-400">${pick1x2.cuota_mejor?.toFixed(2) || '—'}</span>
                    </div>
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">Cuota justa</span>
                        <span class="font-mono">${pick1x2.cuota_justa?.toFixed(2) || '—'}</span>
                    </div>
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">Casa</span>
                        <span>${pick1x2.casa_mejor || '—'}</span>
                    </div>
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">EV</span>
                        <span class="font-mono ${pick1x2.ev > 0 ? 'text-emerald-400' : 'text-gray-500'}">${pick1x2.ev ? (pick1x2.ev > 0 ? '+' : '') + (pick1x2.ev * 100).toFixed(1) + '%' : '—'}</span>
                    </div>
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">Edge</span>
                        <span class="font-mono">${pick1x2.edge ? (pick1x2.edge * 100).toFixed(1) + '%' : '—'}</span>
                    </div>
                    <div class="flex justify-between py-1.5 border-b border-white/5">
                        <span class="text-gray-500">Stake</span>
                        <span class="font-mono font-semibold">$${pick1x2.stake_sugerido?.toFixed(2) || '0.00'}</span>
                    </div>
                    <div class="flex justify-between items-center py-1.5">
                        <span class="text-gray-500">Señal</span>
                        ${renderSignalBadge(pick1x2.senal)}
                    </div>
                </div>
            </div>

            <!-- BLOQUE B: LÍNEAS DE GOLES -->
            <div class="p-6">
                <h4 class="text-xs font-bold text-gray-400 uppercase tracking-widest mb-4 flex items-center gap-2">
                    <span class="w-1.5 h-1.5 rounded-full bg-purple-500"></span>
                    Líneas de Goles (Over/Under)
                </h4>

                <div class="mb-4 p-3 rounded-lg bg-surface-800/50">
                    <span class="text-xs text-gray-500">Total esperado de goles:</span>
                    <span class="text-lg font-bold font-mono text-purple-400 ml-2">${match.lambda_total?.toFixed(2) || '—'}</span>
                </div>

                <div class="space-y-3">
                    ${picksTotals.map(t => renderTotalLine(t)).join('')}
                </div>
            </div>
        </div>
    </div>`;
}

function renderTotalLine(total) {
    const isActive = total.senal !== 'PASAR';
    const borderClass = total.senal === 'METER' ? 'border-emerald-500/30' : total.senal === 'MIRAR' ? 'border-amber-500/30' : 'border-white/5';

    return `
    <div class="rounded-lg border ${borderClass} p-3 ${isActive ? 'bg-surface-800/30' : ''}">
        <div class="flex items-center justify-between mb-2">
            <span class="text-sm font-bold text-white">O/U ${total.linea}</span>
            ${renderSignalBadge(total.senal)}
        </div>
        <div class="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
            <div class="flex justify-between">
                <span class="text-gray-500">P(Over)</span>
                <span class="font-mono">${(total.prob_over * 100).toFixed(1)}%</span>
            </div>
            <div class="flex justify-between">
                <span class="text-gray-500">P(Under)</span>
                <span class="font-mono">${(total.prob_under * 100).toFixed(1)}%</span>
            </div>
            <div class="flex justify-between">
                <span class="text-gray-500">Cuota Over</span>
                <span class="font-mono ${total.best_over_odds ? 'text-brand-400' : 'text-gray-600'}">${total.best_over_odds?.toFixed(2) || '—'}</span>
            </div>
            <div class="flex justify-between">
                <span class="text-gray-500">Cuota Under</span>
                <span class="font-mono ${total.best_under_odds ? 'text-brand-400' : 'text-gray-600'}">${total.best_under_odds?.toFixed(2) || '—'}</span>
            </div>
            <div class="flex justify-between">
                <span class="text-gray-500">Justa Over</span>
                <span class="font-mono text-gray-400">${total.fair_over?.toFixed(2) || '—'}</span>
            </div>
            <div class="flex justify-between">
                <span class="text-gray-500">Justa Under</span>
                <span class="font-mono text-gray-400">${total.fair_under?.toFixed(2) || '—'}</span>
            </div>
            ${isActive ? `
            <div class="flex justify-between col-span-2 pt-1 border-t border-white/5 mt-1">
                <span class="text-gray-500">Pick: <strong class="text-white">${total.lado} ${total.linea}</strong></span>
                <span class="font-mono">EV ${total.ev > 0 ? '+' : ''}${(total.ev * 100).toFixed(1)}% | $${total.stake_sugerido?.toFixed(2) || '0'}</span>
            </div>
            ` : ''}
        </div>
    </div>`;
}

// ═══════════════════════════════════════════════════════════════════════════════
// VIEW: GANADOR (1X2 TABLE)
// ═══════════════════════════════════════════════════════════════════════════════

async function loadGanador() {
    const data = await apiFetch('/api/picks/1x2');
    if (!data) return;
    state.data.picks1x2 = data;

    const tbody = document.getElementById('tbody-1x2');
    const pickLabels = { Home: 'Local', Draw: 'Empate', Away: 'Visita' };

    if (!data.picks || data.picks.length === 0) {
        tbody.innerHTML = '<tr><td colspan="10" class="px-4 py-12 text-center text-gray-500">No hay picks 1X2 disponibles</td></tr>';
        return;
    }

    tbody.innerHTML = data.picks.map(p => `
        <tr class="hover:bg-white/[0.02] transition-colors">
            <td class="px-4 py-3 text-sm font-medium text-white">${p.local} vs ${p.visita}</td>
            <td class="px-4 py-3 text-center">
                <span class="inline-block px-2 py-0.5 rounded text-xs font-bold bg-brand-500/15 text-brand-400">${pickLabels[p.pick] || p.pick}</span>
            </td>
            <td class="px-4 py-3 text-center font-mono text-sm">${(p.prob_real * 100).toFixed(1)}%</td>
            <td class="px-4 py-3 text-center font-mono text-sm font-semibold text-brand-400">${p.cuota_mejor?.toFixed(2) || '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm text-gray-400">${p.cuota_justa?.toFixed(2) || '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm ${p.ev > 0 ? 'text-emerald-400' : 'text-gray-500'}">${p.ev ? (p.ev > 0 ? '+' : '') + (p.ev * 100).toFixed(1) + '%' : '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm">${p.edge ? (p.edge * 100).toFixed(1) + '%' : '—'}</td>
            <td class="px-4 py-3 text-center text-sm text-gray-400">${p.casa_mejor || '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm font-semibold">$${p.stake_sugerido?.toFixed(2) || '0'}</td>
            <td class="px-4 py-3 text-center">${renderSignalBadge(p.senal)}</td>
        </tr>
    `).join('');
}

// ═══════════════════════════════════════════════════════════════════════════════
// VIEW: LÍNEAS (TOTALS TABLE)
// ═══════════════════════════════════════════════════════════════════════════════

async function loadLineas() {
    const data = await apiFetch('/api/picks/totals');
    if (!data) return;
    state.data.picksTotals = data;

    const tbody = document.getElementById('tbody-totals');

    if (!data.picks || data.picks.length === 0) {
        tbody.innerHTML = '<tr><td colspan="11" class="px-4 py-12 text-center text-gray-500">No hay picks de totales disponibles</td></tr>';
        return;
    }

    tbody.innerHTML = data.picks.map(p => `
        <tr class="hover:bg-white/[0.02] transition-colors">
            <td class="px-4 py-3 text-sm font-medium text-white">${p.local} vs ${p.visita}</td>
            <td class="px-4 py-3 text-center font-mono text-sm">${p.linea}</td>
            <td class="px-4 py-3 text-center">
                <span class="inline-block px-2 py-0.5 rounded text-xs font-bold ${p.lado === 'Over' ? 'bg-emerald-500/15 text-emerald-400' : 'bg-blue-500/15 text-blue-400'}">${p.lado}</span>
            </td>
            <td class="px-4 py-3 text-center font-mono text-sm">${(p.prob_real * 100).toFixed(1)}%</td>
            <td class="px-4 py-3 text-center font-mono text-sm font-semibold text-brand-400">${p.cuota_mejor?.toFixed(2) || '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm text-gray-400">${p.cuota_justa?.toFixed(2) || '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm ${p.ev > 0 ? 'text-emerald-400' : 'text-gray-500'}">${p.ev ? (p.ev > 0 ? '+' : '') + (p.ev * 100).toFixed(1) + '%' : '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm">${p.edge ? (p.edge * 100).toFixed(1) + '%' : '—'}</td>
            <td class="px-4 py-3 text-center text-sm text-gray-400">${p.casa_mejor || '—'}</td>
            <td class="px-4 py-3 text-center font-mono text-sm font-semibold">$${p.stake_sugerido?.toFixed(2) || '0'}</td>
            <td class="px-4 py-3 text-center">${renderSignalBadge(p.senal)}</td>
        </tr>
    `).join('');
}

// ═══════════════════════════════════════════════════════════════════════════════
// VIEW: HISTORIAL
// ═══════════════════════════════════════════════════════════════════════════════

let currentHistTab = '1x2';

function showHistorialTab(tab) {
    currentHistTab = tab;
    document.getElementById('hist-tab-1x2').classList.toggle('active', tab === '1x2');
    document.getElementById('hist-tab-totals').classList.toggle('active', tab === 'totals');
    renderHistorialTable();
}

async function loadHistorial() {
    const data = await apiFetch('/api/picks/history');
    if (!data) return;
    state.data.history = data;

    // Stats cards
    const stats1x2 = data.stats_1x2 || {};
    const statsTot = data.stats_totals || {};
    const combined = {
        total: (stats1x2.total || 0) + (statsTot.total || 0),
        ganadas: (stats1x2.ganadas || 0) + (statsTot.ganadas || 0),
        perdidas: (stats1x2.perdidas || 0) + (statsTot.perdidas || 0),
        roi: stats1x2.roi || 0,
    };

    document.getElementById('historial-stats').innerHTML = `
        ${renderStatCard('Total Picks', combined.total, '📊')}
        ${renderStatCard('Ganadas', combined.ganadas, '✅', 'text-emerald-400')}
        ${renderStatCard('Perdidas', combined.perdidas, '❌', 'text-rose-400')}
        ${renderStatCard('ROI 1X2', stats1x2.roi + '%', '📈', stats1x2.roi >= 0 ? 'text-emerald-400' : 'text-rose-400')}
    `;

    renderHistorialTable();
}

function renderHistorialTable() {
    const data = state.data.history;
    if (!data) return;

    const picks = currentHistTab === '1x2' ? data.picks_1x2 : data.picks_totals;
    const tbody = document.getElementById('tbody-historial');
    const pickLabels = { Home: 'Local', Draw: 'Empate', Away: 'Visita' };

    if (!picks || picks.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" class="px-4 py-12 text-center text-gray-500">Sin historial aún</td></tr>';
        return;
    }

    tbody.innerHTML = picks.map(p => {
        const pickText = currentHistTab === '1x2'
            ? (pickLabels[p.pick] || p.pick)
            : `${p.lado} ${p.linea}`;
        const ganancia = p.ganancia || 0;

        return `
        <tr class="hover:bg-white/[0.02] transition-colors">
            <td class="px-4 py-3 text-sm text-gray-400">${p.fecha_partido || '—'}</td>
            <td class="px-4 py-3 text-sm font-medium text-white">${p.local} vs ${p.visita}</td>
            <td class="px-4 py-3 text-center text-sm">${pickText}</td>
            <td class="px-4 py-3 text-center font-mono text-sm">${p.cuota_mejor?.toFixed(2) || '—'}</td>
            <td class="px-4 py-3 text-center">${renderSignalBadge(p.senal)}</td>
            <td class="px-4 py-3 text-center">
                ${p.resultado
                    ? `<span class="inline-block px-2 py-0.5 rounded text-xs font-bold ${p.resultado === 'ganada' ? 'bg-emerald-500/15 text-emerald-400' : 'bg-rose-500/15 text-rose-400'}">${p.resultado.toUpperCase()}</span>`
                    : '<span class="text-gray-600 text-xs">Pendiente</span>'}
            </td>
            <td class="px-4 py-3 text-center font-mono text-sm font-semibold ${ganancia > 0 ? 'text-emerald-400' : ganancia < 0 ? 'text-rose-400' : 'text-gray-500'}">
                ${ganancia !== 0 ? (ganancia > 0 ? '+' : '') + '$' + ganancia.toFixed(2) : '—'}
            </td>
        </tr>`;
    }).join('');
}

// ═══════════════════════════════════════════════════════════════════════════════
// VIEW: BANK
// ═══════════════════════════════════════════════════════════════════════════════

async function loadBank() {
    const data = await apiFetch('/api/bank');
    if (!data) return;
    state.data.bank = data;

    const stats = data.stats || {};

    // Stats cards
    document.getElementById('bank-stats').innerHTML = `
        ${renderStatCard('Balance', '$' + data.balance.toLocaleString('es-MX', { minimumFractionDigits: 2 }), '💰', 'text-emerald-400')}
        ${renderStatCard('ROI', (stats.roi || 0) + '%', '📈', (stats.roi || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400')}
        ${renderStatCard('Ganadas', stats.ganadas || 0, '✅', 'text-emerald-400')}
        ${renderStatCard('Perdidas', stats.perdidas || 0, '❌', 'text-rose-400')}
        ${renderStatCard('Ganancia Neta', '$' + (stats.ganancia_neta || 0).toFixed(2), '💵', (stats.ganancia_neta || 0) >= 0 ? 'text-emerald-400' : 'text-rose-400')}
    `;

    // Bank movements table
    const tbody = document.getElementById('tbody-bank');
    const history = data.history || [];
    tbody.innerHTML = history.map(m => `
        <tr class="hover:bg-white/[0.02] transition-colors">
            <td class="px-4 py-3 text-sm text-gray-400 font-mono">${formatDate(m.fecha)}</td>
            <td class="px-4 py-3 text-sm">${m.evento}</td>
            <td class="px-4 py-3 text-right font-mono text-sm font-semibold ${m.monto >= 0 ? 'text-emerald-400' : 'text-rose-400'}">
                ${m.monto >= 0 ? '+' : ''}$${m.monto.toFixed(2)}
            </td>
            <td class="px-4 py-3 text-right font-mono text-sm text-white">$${m.balance.toFixed(2)}</td>
        </tr>
    `).join('');

    // Bank chart
    renderBankChart(history);
}

function renderBankChart(history) {
    if (state.charts.bank) state.charts.bank.destroy();

    const ctx = document.getElementById('chart-bank');
    if (!ctx || !history.length) return;

    state.charts.bank = new Chart(ctx, {
        type: 'line',
        data: {
            labels: history.map((_, i) => i + 1),
            datasets: [{
                label: 'Balance (MXN)',
                data: history.map(h => h.balance),
                borderColor: '#5c7cfa',
                backgroundColor: 'rgba(92, 124, 250, 0.1)',
                borderWidth: 2,
                fill: true,
                tension: 0.3,
                pointRadius: 3,
                pointBackgroundColor: '#5c7cfa',
                pointBorderColor: '#0f1019',
                pointBorderWidth: 2,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#1a1b2e',
                    borderColor: 'rgba(255,255,255,0.1)',
                    borderWidth: 1,
                    titleColor: '#fff',
                    bodyColor: '#9ca3af',
                    callbacks: {
                        label: ctx => `$${ctx.parsed.y.toFixed(2)} MXN`,
                    },
                },
            },
            scales: {
                x: { display: false },
                y: {
                    grid: { color: 'rgba(255,255,255,0.03)' },
                    ticks: { color: '#6b7280', callback: v => '$' + v },
                },
            },
        },
    });
}

// ═══════════════════════════════════════════════════════════════════════════════
// VIEW: EQUIPOS
// ═══════════════════════════════════════════════════════════════════════════════

async function loadEquipos() {
    const data = await apiFetch('/api/equipos/ratings');
    if (!data) return;
    state.data.equipos = data;

    const equipos = data.equipos || [];

    // Table
    const tbody = document.getElementById('tbody-equipos');
    tbody.innerHTML = equipos.map(e => {
        const golesPJ = e.pj > 0 ? ((e.gf + e.gc) / e.pj) : 0;
        const tendencia = golesPJ > 3 ? '🔥' : golesPJ > 2 ? '📈' : golesPJ > 1 ? '📊' : '📉';

        return `
        <tr class="hover:bg-white/[0.02] transition-colors">
            <td class="px-4 py-3 text-sm font-medium text-white">
                ${e.equipo}
                ${e.muestra_limitada ? '<span class="text-amber-400 text-[10px] ml-1">⚠️</span>' : ''}
            </td>
            <td class="px-4 py-3 text-center font-mono text-sm">${e.pj}</td>
            <td class="px-4 py-3 text-center font-mono text-sm text-emerald-400">${e.gf}</td>
            <td class="px-4 py-3 text-center font-mono text-sm text-rose-400">${e.gc}</td>
            <td class="px-4 py-3 text-center font-mono text-sm font-semibold">${e.ataque.toFixed(2)}</td>
            <td class="px-4 py-3 text-center font-mono text-sm">${e.defensa.toFixed(2)}</td>
            <td class="px-4 py-3 text-center font-mono text-sm text-brand-400">${e.lambda_promedio.toFixed(2)}</td>
            <td class="px-4 py-3 text-center text-lg">${tendencia}</td>
        </tr>`;
    }).join('');

    // Attack chart
    renderAttackChart(equipos.slice(0, 12));
    renderPicksDistChart();
}

function renderAttackChart(topTeams) {
    if (state.charts.attack) state.charts.attack.destroy();

    const ctx = document.getElementById('chart-attack');
    if (!ctx || !topTeams.length) return;

    state.charts.attack = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: topTeams.map(t => t.equipo),
            datasets: [{
                label: 'Ataque',
                data: topTeams.map(t => t.ataque),
                backgroundColor: topTeams.map((_, i) => {
                    const hue = 240 + (i * 10);
                    return `hsla(${hue}, 80%, 65%, 0.7)`;
                }),
                borderRadius: 6,
                borderSkipped: false,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            indexAxis: 'y',
            plugins: { legend: { display: false } },
            scales: {
                x: {
                    grid: { color: 'rgba(255,255,255,0.03)' },
                    ticks: { color: '#6b7280' },
                },
                y: {
                    grid: { display: false },
                    ticks: { color: '#d1d5db', font: { size: 11 } },
                },
            },
        },
    });
}

async function renderPicksDistChart() {
    if (state.charts.picksDist) state.charts.picksDist.destroy();

    const ctx = document.getElementById('chart-picks-dist');
    if (!ctx) return;

    // Fetch counts
    const [d1x2, dTot] = await Promise.all([
        apiFetch('/api/picks/1x2'),
        apiFetch('/api/picks/totals'),
    ]);

    const count1x2 = d1x2?.picks?.length || 0;
    const countTot = dTot?.picks?.length || 0;

    // Count signals
    const meter1x2 = d1x2?.picks?.filter(p => p.senal === 'METER').length || 0;
    const mirar1x2 = d1x2?.picks?.filter(p => p.senal === 'MIRAR').length || 0;
    const meterTot = dTot?.picks?.filter(p => p.senal === 'METER').length || 0;
    const mirarTot = dTot?.picks?.filter(p => p.senal === 'MIRAR').length || 0;

    state.charts.picksDist = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['1X2 METER', '1X2 MIRAR', '1X2 PASAR', 'Tot METER', 'Tot MIRAR', 'Tot PASAR'],
            datasets: [{
                data: [
                    meter1x2, mirar1x2, count1x2 - meter1x2 - mirar1x2,
                    meterTot, mirarTot, countTot - meterTot - mirarTot,
                ],
                backgroundColor: [
                    '#10b981', '#f59e0b', '#374151',
                    '#059669', '#d97706', '#1f2937',
                ],
                borderWidth: 0,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '65%',
            plugins: {
                legend: {
                    position: 'right',
                    labels: {
                        color: '#9ca3af',
                        font: { size: 10 },
                        padding: 8,
                        usePointStyle: true,
                        pointStyleWidth: 8,
                    },
                },
            },
        },
    });
}

// ═══════════════════════════════════════════════════════════════════════════════
// HELPERS
// ═══════════════════════════════════════════════════════════════════════════════

function renderSignalBadge(senal) {
    const classes = {
        METER: 'signal-meter',
        MIRAR: 'signal-mirar',
        PASAR: 'signal-pasar',
    };
    const icons = { METER: '🟢', MIRAR: '🟡', PASAR: '🔴' };
    const cls = classes[senal] || classes.PASAR;
    const icon = icons[senal] || icons.PASAR;

    return `<span class="signal-badge ${cls}">${icon} ${senal || 'PASAR'}</span>`;
}

function renderStatCard(label, value, icon, valueClass = 'text-white') {
    return `
    <div class="glass-card p-4">
        <div class="flex items-center gap-2 mb-1">
            <span class="text-lg">${icon}</span>
            <span class="text-xs text-gray-500 uppercase tracking-wider">${label}</span>
        </div>
        <div class="text-xl font-bold ${valueClass} font-mono">${value}</div>
    </div>`;
}

function formatDate(isoString) {
    if (!isoString) return '—';
    try {
        const d = new Date(isoString);
        return d.toLocaleDateString('es-MX', { day: '2-digit', month: 'short', year: 'numeric' });
    } catch {
        return isoString.slice(0, 10);
    }
}

// ═══════════════════════════════════════════════════════════════════════════════
// ACTIONS
// ═══════════════════════════════════════════════════════════════════════════════

async function triggerRefreshOdds() {
    showToast('Actualizando odds...', 'info');
    const data = await apiFetch('/api/refresh-odds', { method: 'POST' });
    if (data) {
        showToast(`Odds actualizados: ${data.saved_1x2 || 0} 1X2, ${data.saved_totals || 0} totales`, 'success');
        loadCurrentView();
    }
}

async function triggerRebuildPicks() {
    showToast('Recalculando picks...', 'info');
    const data = await apiFetch('/api/rebuild-picks', { method: 'POST' });
    if (data) {
        showToast(`Picks regenerados: ${data.picks_1x2 || 0} 1X2, ${data.picks_totals || 0} totales`, 'success');
        loadCurrentView();
    }
}

async function doDeposit() {
    const input = document.getElementById('deposit-amount');
    const monto = parseFloat(input.value);
    if (!monto || monto <= 0) {
        showToast('Ingresa un monto válido', 'error');
        return;
    }

    const data = await apiFetch('/api/bank/deposit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ monto }),
    });

    if (data) {
        showToast(`Depositados $${monto.toFixed(2)} MXN. Nuevo balance: $${data.balance.toFixed(2)}`, 'success');
        input.value = '';
        loadBank();
        loadBankSidebar();
    }
}

async function doWithdraw() {
    const input = document.getElementById('withdraw-amount');
    const monto = parseFloat(input.value);
    if (!monto || monto <= 0) {
        showToast('Ingresa un monto válido', 'error');
        return;
    }

    const data = await apiFetch('/api/bank/withdraw', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ monto }),
    });

    if (data) {
        showToast(`Retirados $${monto.toFixed(2)} MXN. Nuevo balance: $${data.balance.toFixed(2)}`, 'success');
        input.value = '';
        loadBank();
        loadBankSidebar();
    }
}

async function doInitBank() {
    const input = document.getElementById('init-amount');
    const monto = parseFloat(input.value);
    if (!monto || monto <= 0) {
        showToast('Ingresa un monto válido', 'error');
        return;
    }

    const data = await apiFetch('/api/bank/init', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ monto }),
    });

    if (data) {
        showToast(`Bank inicializado con $${monto.toFixed(2)} MXN.`, 'success');
        input.value = '';
        loadBank();
        loadBankSidebar();
    }
}

async function submitResult() {
    const partidoId = parseInt(document.getElementById('result-match-id').value);
    const golesLocal = parseInt(document.getElementById('result-home-goals').value);
    const golesVisita = parseInt(document.getElementById('result-away-goals').value);

    if (isNaN(partidoId) || isNaN(golesLocal) || isNaN(golesVisita)) {
        showToast('Completa todos los campos', 'error');
        return;
    }

    const data = await apiFetch('/api/resultado', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            partido_id: partidoId,
            goles_local: golesLocal,
            goles_visita: golesVisita,
        }),
    });

    if (data) {
        showToast(`Resultado registrado: ${data.resultado}. Ganancia: $${(data.ganancia_total || 0).toFixed(2)}`, 'success');
        document.getElementById('result-match-id').value = '';
        document.getElementById('result-home-goals').value = '';
        document.getElementById('result-away-goals').value = '';
        loadBankSidebar();
    }
}

// ═══════════════════════════════════════════════════════════════════════════════
// TOAST NOTIFICATIONS
// ═══════════════════════════════════════════════════════════════════════════════

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const colors = {
        success: 'from-emerald-500/20 border-emerald-500/30 text-emerald-300',
        error: 'from-rose-500/20 border-rose-500/30 text-rose-300',
        info: 'from-brand-500/20 border-brand-500/30 text-brand-300',
    };
    const icons = { success: '✅', error: '❌', info: 'ℹ️' };

    const toast = document.createElement('div');
    toast.className = `toast bg-gradient-to-r ${colors[type] || colors.info} border rounded-xl px-4 py-3 text-sm shadow-2xl backdrop-blur-xl flex items-center gap-2 animate-slide-in`;
    toast.innerHTML = `<span>${icons[type] || 'ℹ️'}</span> ${message}`;

    container.appendChild(toast);

    setTimeout(() => {
        toast.classList.add('animate-slide-out');
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}
