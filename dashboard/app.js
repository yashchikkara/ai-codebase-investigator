const state = { data: null, query: '' };
const $ = (selector) => document.querySelector(selector);

async function load() {
    try {
        const response = await fetch('/api/analysis', { cache: 'no-store' });
        if (!response.ok) {
            throw new Error(`Analysis request failed (${response.status})`);
        }
        const payload = await response.json();
        if (!payload || typeof payload !== 'object') {
            throw new Error('Analysis response was not a JSON object.');
        }
        state.data = payload;
        render();
    } catch (error) {
        showDashboardError(error);
    }
}

function render() {
    const data = state.data;
    const risk = data.risk || { repository_risk_score: 0, repository_risk_level: 'LOW', files: [] };
    const source = data.repository_source || {};
    $('#source-type').textContent = source.type === 'github' ? `GitHub / ${source.owner || ''}` : 'Local folder';
    $('#repo-path').textContent = data.repository;
    $('#risk-score').textContent = Number(risk.repository_risk_score || 0).toFixed(1);
    $('#risk-level').textContent = risk.repository_risk_level;
    $('#risk-level').className = `state ${risk.repository_risk_level.toLowerCase()}`;
    $('#risk-bar').style.width = `${risk.repository_risk_score || 0}%`;
    $('#file-count').textContent = `${risk.analyzed_file_count || data.files.length} files`;
    $('#hotspot-count').textContent = `${risk.hotspot_count || 0} hotspots`;
    renderStats(data, risk);
    renderPriorities(data, risk);
    renderDistribution(risk);
    renderTrends(data);
    renderImpact(data);
    renderDetail(data, risk);
    renderML(data);
    renderGraph(data);
    renderFiles(data, risk);
}

function renderStats(data, risk) {
    const summary = data.intelligence?.repository_summary || {};
    const repoFeatures = data.features?.repository || {};
    const stats = [
        ['SOURCE FILES', repoFeatures.total_source_files ?? data.files.length],
        ['DEPENDENCY EDGES', data.graph?.edge_count ?? 0],
        ['RECENT CHANGES', summary.recent_change_count ?? 0],
        ['CONFLICT SIGNALS', summary.conflict_count ?? 0],
    ];
    $('#stats').innerHTML = stats.map(([label, value]) => `<div class="stat"><strong>${escapeHtml(value)}</strong><span>${label}</span></div>`).join('');
}

function renderPriorities(data, risk) {
    const priorities = (data.intelligence?.priorities || []).filter(item => !state.query || item.path.toLowerCase().includes(state.query));
    $('#priority-list').innerHTML = priorities.slice(0, 12).map((item, index) => {
        const reason = item.reasons?.[0]?.detail || item.recommended_action.replaceAll('_', ' ');
        return `<div class="priority-item"><span class="rank">${String(index + 1).padStart(2, '0')}</span><div><div class="file-name">${escapeHtml(item.path)}</div><div class="reason">${escapeHtml(reason)}</div></div><div class="risk-number">${Number(item.priority_score).toFixed(1)}<br><span class="risk-tag">${item.priority_level}</span></div></div>`;
    }).join('') || '<div class="empty">No matching priority files.</div>';
}

function renderDistribution(risk) {
    const counts = { LOW: 0, MEDIUM: 0, HIGH: 0, CRITICAL: 0 };
    (risk.files || []).forEach(item => counts[item.risk_level] = (counts[item.risk_level] || 0) + 1);
    const total = Math.max(1, risk.files?.length || 0);
    $('#risk-distribution').innerHTML = Object.entries(counts).map(([level, count]) => `<div class="dist-row"><span>${level}</span><div class="dist-bar"><span class="${level.toLowerCase()}" style="width:${count / total * 100}%"></span></div><b>${count}</b></div>`).join('');
}

function renderTrends(data) {
    const trends = data.intelligence?.hotspot_trends || [];
    $('#trend-list').innerHTML = trends.slice(0, 8).map(item => `<div class="compact-item"><strong>${escapeHtml(item.path)}</strong><span class="trend-${item.trend}">${item.trend.replaceAll('_', ' ')} / ${Number(item.current_hotspot_score).toFixed(1)}</span></div>`).join('') || '<div class="empty">No history-backed trend signals.</div>';
}

function renderImpact(data) {
    const select = $('#impact-select');
    const files = data.files.map(item => item.relative_path).sort();
    if (!select.options.length) select.innerHTML = files.map(path => `<option value="${escapeAttr(path)}">${escapeHtml(path)}</option>`).join('');
    const selected = select.value || files[0];
    const impact = (data.intelligence?.impacts || []).find(item => item.target_path === selected);
    if (!impact) { $('#impact-view').innerHTML = '<div class="empty">Select a file to calculate its dependency reach.</div>'; return; }
    $('#impact-view').innerHTML = `<strong>${escapeHtml(impact.target_path)}</strong><div class="impact-groups"><div>Dependents<ul>${listItems(impact.transitive_dependents)}</ul></div><div>Dependencies<ul>${listItems(impact.transitive_dependencies)}</ul></div></div>`;
}

function renderDetail(data, risk) {
    const select = $('#detail-select');
    const files = (risk.files || []).map(item => item.path);
    if (!select.options.length) select.innerHTML = files.map(path => `<option value="${escapeAttr(path)}">${escapeHtml(path)}</option>`).join('');
    const item = (risk.files || []).find(entry => entry.path === (select.value || files[0]));
    $('#detail-view').innerHTML = item ? `<div class="detail-score"><strong>${Number(item.risk_score).toFixed(1)}</strong><span class="state ${item.risk_level.toLowerCase()}">${item.risk_level}</span><span class="risk-tag">${item.hotspot_category}</span></div><div class="detail-reasons">${(item.reasons || []).map(reason => `<div>• ${escapeHtml(reason)}</div>`).join('')}</div>` : '<div class="empty">No deterministic risk details.</div>';
}

function renderML(data) {
  const predictions = data.ml_predictions || [];
  if (!predictions.length) { $('#ml-view').innerHTML = '<div class="empty">No model loaded. Predictions are optional and never trained during analysis.</div>'; return; }
  $('#ml-view').innerHTML = predictions.slice(0, 8).map(item => `<div class="compact-item"><strong>${escapeHtml(item.relative_path)}</strong><span>${item.probability == null ? '--' : Number(item.probability).toFixed(2)} / class ${item.predicted_class}</span></div>`).join('');
}

function renderGraph(data) {
  const edges = (data.graph?.edges || []).filter(edge => edge.is_internal);
  const nodes = [...new Set(edges.flatMap(edge => [edge.source, edge.target]))].slice(0, 32);
  if (!nodes.length) { $('#graph-view').innerHTML = '<div class="empty">No internal dependency edges were detected.</div>'; return; }
  const width = 900, height = 310, positions = Object.fromEntries(nodes.map((node, index) => [node, { x: 36 + (index % 6) * 165, y: 32 + Math.floor(index / 6) * 52 }]));
  const lines = edges.slice(0, 70).map(edge => { const a = positions[edge.source], b = positions[edge.target]; return a && b ? `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" />` : ''; }).join('');
  const circles = nodes.map(node => { const p = positions[node]; return `<g><circle cx="${p.x}" cy="${p.y}" r="5"></circle><text x="${p.x + 10}" y="${p.y + 4}">${escapeHtml(shorten(node))}</text></g>`; }).join('');
  $('#graph-view').innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Dependency graph">${lines}${circles}</svg>`;
}

function shorten(path) { return path.length > 24 ? `…${path.slice(-23)}` : path; }

function renderFiles(data, risk) {
  const riskMap = Object.fromEntries((risk.files || []).map(item => [item.path, item]));
  const files = data.files.filter(item => !state.query || item.relative_path.toLowerCase().includes(state.query));
  $('#explorer-count').textContent = `${files.length} shown`;
  $('#file-table').innerHTML = files.slice(0, 100).map(file => { const item = riskMap[file.relative_path] || {}; return `<div class="file-row"><span class="file-name">${escapeHtml(file.relative_path)}</span><span>${escapeHtml(file.language)}</span><span>${item.risk_score != null ? Number(item.risk_score).toFixed(1) : '--'}</span><span>${escapeHtml(item.hotspot_category || 'stable')}</span></div>`; }).join('') || '<div class="empty">No files found.</div>';
}

function listItems(items) { return items?.length ? items.slice(0, 8).map(item => `<li>${escapeHtml(item)}</li>`).join('') : '<li>None</li>'; }
function escapeHtml(value) { const div = document.createElement('div'); div.textContent = String(value); return div.innerHTML; }
function escapeAttr(value) { return String(value).replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;'); }
$('#search').addEventListener('input', event => { state.query = event.target.value.toLowerCase(); render(); });
$('#impact-select').addEventListener('change', renderImpact);
$('#detail-select').addEventListener('change', () => renderDetail(state.data, state.data.risk || { files: [] }));

function showDashboardError(error) {
    const message = error instanceof Error ? error.message : String(error);
    const repositoryPath = $('#repo-path');
    if (repositoryPath) repositoryPath.textContent = 'Analysis unavailable';
    const sourceType = $('#source-type');
    if (sourceType) sourceType.textContent = 'Source unavailable';
    document.body.insertAdjacentHTML('beforeend', `<div class="dashboard-error" role="alert"><strong>Unable to load analysis data</strong><span>${escapeHtml(message)}</span></div>`);
    const score = $('#risk-score');
    if (score) score.textContent = '--';
    const level = $('#risk-level');
    if (level) level.textContent = 'No data available';
    ['stats', 'priority-list', 'risk-distribution', 'trend-list', 'impact-view', 'detail-view', 'ml-view', 'graph-view', 'file-table'].forEach(id => {
        const element = document.getElementById(id);
        if (element) element.innerHTML = '<div class="empty">No data available.</div>';
    });
}

window.addEventListener('error', event => showDashboardError(event.error || event.message));
window.addEventListener('unhandledrejection', event => showDashboardError(event.reason));
load();