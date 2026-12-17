const paths={
plus:'M12 5v14M5 12h14',minus:'M5 12h14',open:'M3 18V5h7l2 3h8v3M3 19l3-8h16l-3 8Z',
save:'M4 4h13l3 3v13H4ZM8 4v6h8V4M8 20v-6h8v6',download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
upload:'M12 16V3M7 8l5-5 5 5M4 15v5h16v-5',scan:'M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5M3 12h18M8 8h3m3 8h2',
undo:'M9 5 4 10l5 5M4 10h10q6 0 6 6v2',redo:'M15 5l5 5-5 5m5-5H10q-6 0-6 6v2',
ccw:'M4 4v6h6M4 10a8 8 0 1 1 1 7',cw:'M20 4v6h-6m6 0a8 8 0 1 0-1 7',
crop:'M6 2v16h16M2 6h16v16',image:'M3 4h18v16H3ZM3 17l6-6 4 4 3-3 5 5M16 8h.2',
table:'M3 4h18v16H3ZM3 10h18M3 15h18M10 10v10',
box:'M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10M8 5l9 5',
guides:'M5 3v18M19 3v18M2 6h20M2 18h20M12 8v2m0 4v2',
help:'M12 22a10 10 0 1 1 .01 0M9 9a3 3 0 1 1 4 3q-1 .5-1 2m0 3h.01',
fit:'M3 9V4h5m8 0h5v5m0 6v5h-5M8 20H3v-5M8 9h8v6H8Z',
select:'M5 3l15 10-7 1-4 7Z',lane:'M5 4v16M19 4v16M9 6h6m-6 5h6m-6 6h6',
marker:'M6 3v18M6 4h12M6 8h8m-8 4h12m-12 4h8m-8 4h12',
group:'M3 9V5h18v4M5 13v6m7-6v6m7-6v6',text:'M4 8V4h16v4M12 4v16M8 20h8',
pan:'M7 13V5a1.6 1.6 0 0 1 3.2 0v6-8a1.6 1.6 0 0 1 3.2 0v8-6a1.6 1.6 0 0 1 3.2 0v7-4a1.6 1.6 0 0 1 3.2 0v6q0 8-7 8-4 0-7-5l-3-5q0-3 3-1Z',
zoom:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6M7 10h6m-3-3v6',
trash:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',close:'M6 6l12 12M6 18 18 6',
settings:'M4 6h5m4 0h7M4 12h10m4 0h2M4 18h2m4 0h10M9 4v4h4V4ZM14 10v4h4v-4ZM6 16v4h4v-4Z'}
export const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="'+paths[k]+'"/></svg>'
document.querySelectorAll('[data-icon]').forEach(b=>b.insertAdjacentHTML('afterbegin',icon(b.dataset.icon)))
