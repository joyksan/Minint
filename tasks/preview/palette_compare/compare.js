document.querySelectorAll('#tabs button').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('#tabs button').forEach(x => x.classList.toggle('on', x === b));
  document.getElementById('tab-scenes').hidden = b.dataset.tab !== 'scenes';
  document.getElementById('tab-colors').hidden = b.dataset.tab !== 'colors';
}));

// base64는 IMGS에 한 번만 싣고 모든 뷰가 같은 src를 참조한다.
let weight = DEFW;
const scenes = [...document.querySelectorAll('.scene')];

function render(sc) {
  const d = IMGS[sc.dataset.scene];
  const [imgB, imgA] = sc.querySelectorAll('.side img');
  imgB.src = d.before;
  imgA.src = d['w' + weight];
  sc.querySelector('.acap').textContent = `AFTER · JetBrains Mono ${weight} ${WN[weight]}`;
  sc.querySelector('.slider .b').src = d.before;
  sc.querySelector('.slider .a').src = d['w' + weight];
  const single = sc.querySelector('.single img');
  single.dataset.before = d.before; single.dataset.after = d['w' + weight];
  if (!sc.querySelector('.single').hidden) single.src = single.dataset[sc.dataset.mode];
  const wv = sc.querySelector('.weights');
  if (!wv.dataset.built) {
    wv.dataset.built = '1';
    wv.innerHTML = '<figure><figcaption>BEFORE · Cascadia Mono 400</figcaption><img></figure>' +
      Object.keys(WN).filter(w => d['w' + w]).map(w => `<figure><figcaption>${w} ${WN[w]}</figcaption><img></figure>`).join('');
    const ims = wv.querySelectorAll('img');
    ims[0].src = d.before;
    Object.keys(WN).filter(w => d['w' + w]).forEach((w, i) => { ims[i + 1].src = d['w' + w]; });
  }
}

scenes.forEach(sc => {
  const views = { side: sc.querySelector('.side'), weights: sc.querySelector('.weights'), slide: sc.querySelector('.slide'), single: sc.querySelector('.single') };
  sc.dataset.mode = 'side';
  render(sc);
  sc.querySelectorAll('.modes button').forEach(b => b.addEventListener('click', () => {
    sc.querySelectorAll('.modes button').forEach(x => x.classList.toggle('on', x === b));
    const m = b.dataset.mode;
    sc.dataset.mode = m;
    views.side.hidden = m !== 'side';
    views.weights.hidden = m !== 'weights';
    views.slide.hidden = m !== 'slide';
    views.single.hidden = !(m === 'before' || m === 'after');
    if (m === 'before' || m === 'after') { const i = views.single.querySelector('img'); i.src = i.dataset[m]; }
  }));
  const range = sc.querySelector('.slider input'), clip = sc.querySelector('.clip'), knob = sc.querySelector('.knob');
  range.addEventListener('input', () => {
    clip.style.clipPath = `inset(0 0 0 ${range.value}%)`;
    knob.style.left = range.value + '%';
  });
});

// 전역 굵기 선택 — 모든 장면의 AFTER에 즉시 반영
document.querySelectorAll('#fontbar button').forEach(b => b.addEventListener('click', () => {
  weight = Number(b.dataset.w);
  document.querySelectorAll('#fontbar button').forEach(x => x.classList.toggle('on', x === b));
  scenes.forEach(render);
}));
