const state = { data: null, query: '', loading: false, requestId: 0 };
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const riskColors = { LOW: '#22d36e', MEDIUM: '#facc15', HIGH: '#ef3340', CRITICAL: '#a855f7' };

function esc(v) {
    const d = document.createElement('div');
    d.textContent = String(v ? ? '');
    return d.innerHTML
}

function attr(v) { return esc(v).replaceAll('"', '&quot;') }

function num(v, d = 0) { const n = Number(v); return Number.isFinite(n) ? n : d }

function empty(m) { return `<div class="empty">${esc(m)}</div>` }

function tab(name) {
    const target = name === 'explorer' ? 'quality' : name;
    $$('.side-link').forEach(x => x.classList.toggle('active', x.dataset.tab === name));
    $$('.tab-panel').forEach(x => x.classList.toggle('active', x.id === target));
    const fileTable = $('#file-table');
    if (name === 'explorer' && fileTable) fileTable.scrollIntoView({ block: 'start' });
    window.scrollTo({ top: 0, behavior: 'smooth' })
}

function bindNavigation() {
    $$('.side-link,[data-tab].panel-action,[data-tab].mini-link').forEach(el => el.addEventListener('click', () => tab(el.dataset.tab)));
    $('#sidebar-analyze').addEventListener('click', () => {
        $('#analyzer-hero').scrollIntoView({ behavior: 'smooth' });
        $('#repo-input').focus()
    });
    $('#sidebar-refresh').addEventListener('click', load);
}
async function getJson(url) { const r = await fetch(url, { cache: 'no-store' }); if (!r.ok) throw new Error(`Request failed (${r.status})`); return r.json() }
async function analyzeRepository(value) {
    value = String(value || '').trim();
    if (!value) return showError(new Error('Please enter a valid public GitHub HTTPS URL.'));
    if (state.loading) return;
    const requestId = ++state.requestId;
    state.loading = true;
    const b = $('#analyze-button');
    b.disabled = true;
    b.querySelector('.button-text').textContent = 'Analyzing…';
    b.querySelector('.button-spinner').classList.remove('hidden');
    $('#analyze-status').textContent = 'Cloning repository…';
    $('#error').classList.add('hidden');
    try {
        const r = await fetch('/api/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ repository: value }) });
        const body = await r.json();
        if (!r.ok || !body.ok) throw new Error(body.error || `Analysis failed (${r.status})`);
        if (requestId !== state.requestId) return;
        $('#analyze-status').textContent = 'Analyzing codebase…';
        await load(false, true, requestId);
        if (requestId !== state.requestId) return;
        const source = body.repository_source || {};
        if (source.type === 'github' && source.url) localStorage.setItem('aci.repository', JSON.stringify({ type: source.type, name: source.name, url: source.url, owner: source.owner }));
        $('#analyze-status').textContent = 'Analysis complete — explore the signals below.';
        tab('overview')
    } catch (e) {
        if (requestId === state.requestId) {
            showError(new Error(`GitHub analysis failed: ${e.message||e}`));
            $('#analyze-status').textContent = 'Analysis failed.'
        }
    } finally {
        if (requestId === state.requestId) {
            state.loading = false;
            b.disabled = false;
            b.querySelector('.button-spinner').classList.add('hidden');
            b.querySelector('.button-text').textContent = 'Analyze Repository'
        }
    }
}
async function load(showLoading = true, force = false, requestId = state.requestId) {
    if (state.loading && !force) return;
    state.loading = showLoading;
    $('#refresh').disabled = true;
    try {
        const d = await getJson('/api/analysis');
        if (requestId !== state.requestId) return;
        state.data = d;
        $('#loading').classList.add('hidden');
        $('#error').classList.add('hidden');
        render(d)
    } catch (e) {
        if (requestId === state.requestId) {
            $('#loading').classList.add('hidden');
            showError(e)
        }
    } finally {
        if (requestId === state.requestId) {
            state.loading = false;
            $('#refresh').disabled = false
        }
    }
}

function render(d) {
    const o = d.overview || {},
        h = d.health || {},
        r = d.risk || {},
        q = d.quality || {},
        s = d.repository_source || {};
    const name = o.name || s.name || d.metadata ? .name || 'Repository';
    $('#source-type').textContent = s.type === 'github' ? `GitHub / ${s.owner||''}/${s.name||''}` : 'Local folder';
    $('#repo-path').textContent = s.type === 'github' ? `${s.owner||''}/${s.name||''}` : d.repository || 'Local workspace';
    $('#repo-name').textContent = name;
    $('#repo-full-name').textContent = s.type === 'github' ? `${s.owner||''} / ${s.name||name}` : name;
    $('#repo-subtitle').textContent = `${num(o.source_files,d.metadata?.source_files_count||0)} source files · ${num(o.dependency_count)} internal edges · ${num(o.hotspot_count)} hotspots`;
    $('#repo-description').textContent = s.type === 'github' ? 'GitHub repository analyzed from a temporary read-only clone.' : 'Local repository analyzed from the selected workspace.';
    const link = s.url || '';
    ['#repo-link', '#open-repo'].forEach(id => {
        const el = $(id);
        if (link) {
            el.href = link;
            el.classList.remove('hidden')
        } else el.classList.add('hidden')
    });
    renderTags(o, s, q);
    renderMetrics(d, o, h, r, q);
    renderRisk(d, o, r);
    renderRiskList(d, r);
    renderActivity(d, o);
    renderInsights(d, o);
    renderLanguages(o);
    renderHealth(d, h);
    renderDebt(d);
    renderGraph(d);
    renderQuality(d, q);
    renderFiles(d, r);
    populateSelects(d);
    renderCompare(d);
    renderSnapshot(d);
}

function renderTags(o, s, q) {
    const tags = [];
    if (s.default_branch) tags.push(`⑂ ${s.default_branch}`);
    const langs = Object.entries(o.languages || {}).sort((a, b) => b[1] - a[1]);
    if (langs[0]) tags.push(`● ${langs[0][0]}`);
    tags.push(`▣ ${num(o.total_files)} files`);
    if (o.git_activity ? .available) tags.push(`↗ ${num(o.git_activity.contributors)} contributors`);
    tags.push(`◉ ${num(o.total_lines)} LOC`);
    $('#repo-tags').innerHTML = tags.map(x => `<span class="tag">${esc(x)}</span>`).join('')
}

function scoreFromHealth(h, name, fallback = 50) { const x = (h.dimensions || []).find(d => String(d.name).toLowerCase().includes(name)); return x ? num(x.score) : fallback }

function debtScore(d) { const a = d.tech_debt || []; if (!a.length) return 0; const weights = { LOW: 10, MODERATE: 35, HIGH: 65, CRITICAL: 90 }; return Math.round(a.reduce((s, x) => s + (weights[x.level] || 20), 0) / a.length) }

function renderMetrics(d, o, h, r, q) {
    const health = num(h.score, 100 - num(r.repository_risk_score));
    const maintain = Math.round(scoreFromHealth(h, 'file_size', health) * .5 + scoreFromHealth(h, 'complexity', health) * .5);
    const debt = debtScore(d);
    const source = num(o.source_files, d.metadata ? .source_files_count);
    const test = num(o.test_files);
    const testSignal = source ? Math.round(Math.min(100, test / source * 100)) : 0;
    const cards = [
        ['♡', 'Overall Health', health.toFixed(0), h.label || 'Analytical score', '#22e07b'],
        ['♢', 'Codebase Risk', num(r.repository_risk_score).toFixed(0), r.repository_risk_level || 'LOW', '#facc15'],
        ['◌', 'Technical Debt', debt ? `${debt}` : 'Low', debt > 70 ? 'High' : debt > 40 ? 'Moderate' : 'Low', '#a855f7'],
        ['⌘', 'Maintainability', maintain.toFixed(0), maintain >= 75 ? 'Good' : maintain >= 50 ? 'Fair' : 'Needs attention', '#22b7ff'],
        ['♙', 'Test Coverage Signal', `${testSignal}%`, q.note ? 'Heuristic — not runtime coverage' : 'Test/source ratio', '#f43f8f'],
        ['▣', 'Files Analyzed', num(o.total_files, d.files ? .length || 0).toLocaleString(), 'Total files', '#22d3c7']
    ];
    $('#metric-cards').innerHTML = cards.map(([icon, label, val, sub, color]) => `<article class="metric-card" style="--card-color:${color};--card-line:${color}33;--card-glow:${color}18"><div class="metric-icon">${icon}</div><div class="metric-label">${label}</div><div class="metric-value">${esc(val)}</div><div class="metric-sub">${esc(sub)}</div></article>`).join('');
    $('#quality-stats').innerHTML = cards.slice(0, 5).map(([icon, label, val, sub, color]) => `<article class="metric-card" style="--card-color:${color}"><div class="metric-label">${label}</div><div class="metric-value">${esc(val)}</div><div class="metric-sub">${esc(sub)}</div></article>`).join('')
}

function renderRisk(d, o, r) {
    const counts = { LOW: 0, MEDIUM: 0, HIGH: 0, CRITICAL: 0, ...(o.risk_distribution || {}) };
    const total = Math.max(1, Object.values(counts).reduce((a, b) => a + num(b), 0));
    let angle = 0;
    const parts = [];
    for (const k of Object.keys(counts)) {
        const deg = num(counts[k]) / total * 360;
        parts.push(`${riskColors[k]} ${angle}deg ${angle+deg}deg`);
        angle += deg
    }
    $('#risk-donut').style.background = `conic-gradient(${parts.join(',')})`;
    $('#risk-total').textContent = total;
    $('#risk-legend').innerHTML = Object.entries(counts).map(([k, c]) => `<div class="legend-row"><i class="legend-dot" style="background:${riskColors[k]}"></i><span>${k[0]+k.slice(1).toLowerCase()} Risk</span><b>${num(c)} <small>(${(num(c)/total*100).toFixed(1)}%)</small></b></div>`).join('');
    $('#risk-bars').innerHTML = Object.entries(counts).map(([k, c]) => `<div class="bar-row"><span>${k}</span><div class="bar-track"><i style="width:${num(c)/total*100}%;background:${riskColors[k]}"></i></div><b>${num(c)}</b></div>`).join('')
}

function renderRiskList(d, r) {
    const items = [...(r.files || [])].sort((a, b) => num(b.risk_score) - num(a.risk_score));
    const html = items.slice(0, 7).map(x => `<div class="risk-item"><div><b>${esc(x.path)}</b><small>${esc(x.hotspot_category||'risk signal')}</small></div><span class="severity ${String(x.risk_level||'low').toLowerCase()}">${esc(x.risk_level||'LOW')}</span><span class="risk-score">${num(x.risk_score).toFixed(0)}</span></div>`).join('');
    $('#top-risky').innerHTML = html || empty('No risk-scored files.');
    $('#risk-table').innerHTML = html || empty('No risk-scored files.')
}

function renderActivity(d, o) {
    const histories = d.git_history ? .files || {};
    const items = Object.entries(histories).map(([path, h]) => ({ path, ...h })).sort((a, b) => num(b.recent_churn) - num(a.recent_churn));
    const max = Math.max(1, ...items.slice(0, 24).map(x => num(x.recent_churn)));
    $('#activity-chart').innerHTML = items.slice(0, 24).map(x => `<i class="activity-bar" title="${attr(x.path)}: ${num(x.recent_churn)} recent churn" style="height:${Math.max(8,num(x.recent_churn)/max*100)}%"></i>`).join('') || '<span class="muted">Git history unavailable</span>';
    $('#activity-meta').textContent = o.git_activity ? .available ? `${num(o.git_activity.recent_commit_count)} recent commits` : 'Git unavailable';
    $('#activity-summary').innerHTML = `<span>${num(o.git_activity?.contributors)} contributors</span><span>${num(o.git_activity?.recent_churn)} recent churn</span><span>${num(o.recently_changed_count)} changed files</span>`;
    $('#activity-list').innerHTML = items.slice(0, 14).map(x => `<div class="activity-row"><div><b>${esc(x.path)}</b><small>${num(x.recent_commit_count)} recent commits · ${num(x.days_since_last_change)}d since change</small></div><span class="churn">+${num(x.lines_added)} / -${num(x.lines_deleted)}</span></div>`).join('') || empty('Git history is unavailable for this repository.');
    $('#git-summary').innerHTML = [
        ['Commits', o.git_activity ? .commit_count ? ? '—', 'Total indexed'],
        ['Recent commits', o.git_activity ? .recent_commit_count ? ? '—', `${num(o.git_activity?.recent_days,30)} day window`],
        ['Contributors', o.git_activity ? .contributors ? ? '—', 'Distinct authors'],
        ['Churn', o.git_activity ? .churn ? ? '—', 'Added + deleted lines']
    ].map(x => metricRow(x[0], x[1], x[2], '')).join('')
}

function renderInsights(d, o) {
    const priorities = d.intelligence ? .priorities || [];
    const issues = d.quality ? .issues || [];
    const debt = d.tech_debt || [];
    const items = [];
    if (priorities[0]) items.push(['Priority hotspot', priorities[0].path, priorities[0].reasons ? .[0] ? .detail || priorities[0].recommended_action || 'High combined risk signal.']);
    if (debt[0]) items.push(['Technical debt', String(debt[0].name).replaceAll('_', ' '), debt[0].evidence ? .[0] || 'Structural debt signal detected.']);
    if (issues[0]) items.push(['Quality concern', issues[0].title, issues[0].evidence ? .[0] || issues[0].recommendation || 'Quality threshold exceeded.']);
    if (!items.length) items.push(['Repository signal', 'No urgent blocker detected', 'Current measurable signals do not indicate an immediate repository-wide concern.']);
    const html = items.map(x => `<article class="insight"><span class="signal">✦ ${esc(x[0])}</span><h4>${esc(x[1])}</h4><p>${esc(x[2])}</p></article>`).join('');
    $('#overview-insights').innerHTML = html;
    $('#insights-full').innerHTML = (items.concat((o.recommendations || []).slice(0, 4).map(x => ['Recommendation', 'Next best action', x]))).map(x => `<article class="insight"><span class="signal">✦ ${esc(x[0])}</span><h4>${esc(x[1])}</h4><p>${esc(x[2])}</p></article>`).join('')
}

function renderLanguages(o) {
    const e = Object.entries(o.languages || {}).sort((a, b) => b[1] - a[1]).slice(0, 9);
    const total = Math.max(1, e.reduce((s, x) => s + num(x[1]), 0));
    $('#languages').innerHTML = e.map(([k, v]) => `<div class="language-row"><span>${esc(k)}</span><div class="language-track"><i style="width:${num(v)/total*100}%"></i></div><b>${(num(v)/total*100).toFixed(1)}%</b></div>`).join('') || empty('No language data.')
}

function renderHealth(d, h) {
    $('#health-dimensions').innerHTML = (h.dimensions || []).map(x => metricRow(x.name.replaceAll('_', ' '), num(x.score).toFixed(0), x.label, x.note)).join('') || empty('Health data unavailable.');
    $('#health-recommendations').innerHTML = listText(h.recommendations);
    $('#health-positives').innerHTML = listText(h.positives);
    $('#health-negatives').innerHTML = listText(h.negatives)
}

function renderDebt(d) { $('#tech-debt').innerHTML = (d.tech_debt || []).map(x => `<article class="debt-card"><span class="severity ${String(x.level||'low').toLowerCase()}">${esc(x.level||'LOW')}</span><h3>${esc(String(x.name||'').replaceAll('_',' '))}</h3><p>${esc((x.evidence||[]).join(' · '))}</p><small>${esc((x.files||[]).slice(0,4).join(', ')||'No files listed')}</small></article>`).join('') || empty('No technical debt indicators detected.') }

function renderGraph(d) {
    const edges = (d.graph ? .edges || []).filter(x => x.is_internal);
    const nodes = [...new Set(edges.flatMap(x => [x.source, x.target]))].slice(0, 42);
    $('#graph-count').textContent = `${nodes.length} nodes · ${edges.length} internal edges`;
    if (!nodes.length) { $('#graph-view').innerHTML = empty('No internal dependency edges were detected.'); return }
    const w = 1200,
        h = 380,
        pos = Object.fromEntries(nodes.map((n, i) => [n, { x: 55 + (i % 7) * 175, y: 35 + Math.floor(i / 7) * 55 }]));
    const lines = edges.slice(0, 100).map(e => {
        const a = pos[e.source],
            b = pos[e.target];
        return a && b ? `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}"/>` : ''
    }).join('');
    const labels = nodes.map(n => { const p = pos[n]; return `<g><circle cx="${p.x}" cy="${p.y}" r="5"/><text x="${p.x+10}" y="${p.y+3}">${esc(shorten(n,27))}</text></g>` }).join('');
    $('#graph-view').innerHTML = `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet">${lines}${labels}</svg>`
}

function renderQuality(d, q) {
    $('#quality-issues').innerHTML = (q.issues || []).map(x => `<div class="stack-item"><span class="severity ${String(x.severity||'low').toLowerCase()}">${esc(x.severity||'INFO')}</span> <b>${esc(x.title)}</b><p>${esc(x.evidence?.[0]||'')}</p></div>`).join('') || empty('No quality concerns exceeded thresholds.');
    $('#quality-recommendations').innerHTML = (q.recommendations || []).map(x => `<div class="stack-item"><b>${esc(x.title)}</b><p>${esc(x.action)}</p></div>`).join('') || empty('No recommendations.');
}

function renderFiles(d, r) {
    const map = Object.fromEntries((r.files || []).map(x => [x.path, x]));
    const files = (d.files || []).filter(x => !state.query || x.relative_path.toLowerCase().includes(state.query));
    $('#explorer-count').textContent = `${files.length} shown`;
    $('#file-table').innerHTML = `<div class="file-row"><span>Path</span><span>Language</span><span>Risk</span><span>Hotspot</span></div>` + files.slice(0, 180).map(f => { const x = map[f.relative_path] || {}; return `<div class="file-row"><span title="${attr(f.relative_path)}">${esc(f.relative_path)}</span><span>${esc(f.language)}</span><span>${x.risk_score==null?'—':num(x.risk_score).toFixed(0)}</span><span>${esc(x.hotspot_category||'stable')}</span></div>` }).join('')
}

function populateSelects(d) {
    const files = (d.files || []).map(x => x.relative_path).sort();
    ['compare-a', 'compare-b'].forEach((id, i) => {
        const s = $('#' + id);
        const old = s.value;
        s.innerHTML = files.map(x => `<option value="${attr(x)}">${esc(x)}</option>`).join('');
        if (old && files.includes(old)) s.value = old;
        else if (i && files[1]) s.value = files[1]
    })
}
async function renderCompare(d) {
    const a = $('#compare-a').value,
        b = $('#compare-b').value;
    if (!a || !b) { $('#file-compare-view').innerHTML = empty('Select two files.'); return }
    try {
        const x = await getJson(`/api/compare-files?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
        $('#file-compare-view').innerHTML = (x.metrics || []).map(m => metricRow(m.metric.replaceAll('_', ' '), `${m.value_a??'—'} / ${m.value_b??'—'}`, m.winner, m.unit)).join('') || empty('No comparison metrics.')
    } catch (e) { $('#file-compare-view').innerHTML = empty(e.message) }
}
async function renderSnapshot() {
    try {
        const x = await getJson('/api/snapshot');
        $('#snapshot-view').innerHTML = `<pre>${esc(JSON.stringify(x,null,2))}</pre>`
    } catch (e) { $('#snapshot-view').innerHTML = empty('Snapshot unavailable.') }
}

function metricRow(n, v, l, note) { return `<div class="metric-row"><span>${esc(n)}</span><b>${esc(v)}</b><i>${esc(l||'')}</i><small>${esc(note||'')}</small></div>` }

function listText(a) { return a ? .length ? a.map(x => `<div class="stack-item">${esc(x)}</div>`).join('') : empty('No entries.') }

function shorten(v, n) { return String(v).length > n ? '…' + String(v).slice(-(n - 1)) : String(v) }

function showError(e) {
    $('#error').classList.remove('hidden');
    $('#error').textContent = e instanceof Error ? e.message : String(e)
}
$('#repo-form').addEventListener('submit', e => {
    e.preventDefault();
    analyzeRepository($('#repo-input').value)
});
$('#use-local').addEventListener('click', () => {
    const p = window.prompt('Enter the full local repository folder path:');
    if (p) {
        $('#repo-input').value = p;
        analyzeRepository(p)
    }
});
$('#refresh').addEventListener('click', load);
$('#risk-search').addEventListener('input', e => {
    state.query = e.target.value.toLowerCase();
    renderFiles(state.data, state.data.risk || {})
});
$('#search').addEventListener('input', e => {
    state.query = e.target.value.toLowerCase();
    renderFiles(state.data, state.data.risk || {})
});
$('#compare-a').addEventListener('change', () => renderCompare(state.data));
$('#compare-b').addEventListener('change', () => renderCompare(state.data));
$('#download-snapshot').addEventListener('click', async() => {
    try {
        const x = await getJson('/api/snapshot');
        const u = URL.createObjectURL(new Blob([JSON.stringify(x, null, 2)], { type: 'application/json' }));
        const a = document.createElement('a');
        a.href = u;
        a.download = `${x.repository||'repository'}-snapshot.json`.replace(/[^a-zA-Z0-9._-]+/g, '-');
        a.click();
        URL.revokeObjectURL(u)
    } catch (e) { showError(e) }
});
window.addEventListener('error', e => showError(e.error || e.message));
window.addEventListener('unhandledrejection', e => showError(e.reason));
bindNavigation();
try { const saved = JSON.parse(localStorage.getItem('aci.repository') || 'null'); if (saved ? .type === 'github' && saved.url) $('#repo-input').value = saved.url } catch (e) { localStorage.removeItem('aci.repository') }
load();