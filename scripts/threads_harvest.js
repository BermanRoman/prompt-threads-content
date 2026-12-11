// Сборщик ленты Threads для разведки (roles/scout.md, methodology.md, Раздел 11). Только чтение.
//
// Запуск: вкладка threads.com с выполненным входом, консоль разработчика или инструмент выполнения JS агента.
// Threads запрещает eval (CSP): файл вставляется целиком; после перезагрузки страницы — вставить заново.
// Разметка Threads меняется без предупреждения: если счётчики пустые, сборщик устарел — сверяй глазами.
//
// 1) Лента «Для вас»: открыть https://www.threads.com/, вставить файл, вызвать __collect('лента', 20) 2–3 раза.
// 2) __top(72, 30) — посты моложе 72 ч по скорости (лайки + 3 × ответы) в час.
// 3) Перед выводом открыть отобранный пост: счётчики ленты устаревают и округляются.
//
// Хранилище — localStorage['__threadsScout'] в браузере (полный адрес нужен, чтобы открыть пост заново).
// В отчёт __top попадают скорость, возраст, счётчики, ID поста и начало текста — без ника автора.
// Найти пост по ID: __open('ID'). После работы — __reset().
// Счётчики берутся по порядку кнопок карточки: при нулевых лайках значения могут сдвинуться — сверяй глазами. В рабочие файлы проекта переносятся
// темы и форматы своими словами, а не ники и чужие тексты (roles/scout.md).

(function () {
  const KEY = '__threadsScout';
  const num = (t) => {
    t = String(t).replace(/\s/g, '').replace(',', '.');
    let m = 1;
    if (/тыс|k$/i.test(t)) { m = 1e3; t = t.replace(/тыс\.?|k$/i, ''); }
    if (/млн|m$/i.test(t)) { m = 1e6; t = t.replace(/млн|m$/i, ''); }
    return Math.round(parseFloat(t) * m) || 0;
  };
  const isCount = (t) => /^[\d\s,.]+(тыс\.?|млн|k|m)?$/i.test(t);
  const load = () => JSON.parse(localStorage.getItem(KEY) || '{}');
  const save = (s) => localStorage.setItem(KEY, JSON.stringify(s));

  const card = (a) => {
    let box = a;
    while (box.parentElement && box.parentElement.querySelectorAll('time').length === 1) box = box.parentElement;
    return box;
  };

  window.__collect = async (label = 'лента', scrolls = 20) => {
    const store = load();
    let added = 0;
    const grab = () => {
      for (const a of document.querySelectorAll('a[href*="/post/"]')) {
        const tm = a.querySelector('time');
        if (!tm) continue;
        const path = a.getAttribute('href').split('?')[0];
        if (store[path]) continue;
        const box = card(a);
        const counts = [...box.querySelectorAll('div[role=button] span')]
          .map((s) => s.innerText.trim()).filter((t) => t && isCount(t));
        const n = counts.filter((v, i) => i % 2 === 0).map(num);
        const text = [...box.querySelectorAll('span[dir=auto]')].map((s) => s.innerText.trim())
          .filter((s) => s && !isCount(s) && !/^\d{2}\.\d{2}\.\d{4}$/.test(s)).slice(1).join(' ');
        store[path] = { time: tm.getAttribute('datetime'), likes: n[0] || 0, replies: n[1] || 0,
          reposts: n[2] || 0, text: text.slice(0, 300), label };
        added++;
      }
    };
    for (let i = 0; i < scrolls; i++) {
      grab();
      window.scrollBy(0, 4000);
      await new Promise((r) => setTimeout(r, 1800));
    }
    grab();
    save(store);
    return label + ': +' + added + ', всего ' + Object.keys(store).length;
  };

  window.__top = (maxHours = 72, n = 30) => {
    const now = Date.now();
    return Object.entries(load()).map(([path, p]) => {
      const h = Math.max(1, (now - Date.parse(p.time)) / 36e5);
      return { path, h: Math.round(h), l: p.likes, r: p.replies,
        id: path.split('/post/')[1] || '?', v: Math.round((p.likes + 3 * p.replies) / h), t: p.text.slice(0, 120) };
    })
      .filter((p) => p.h < maxHours && p.v < 1e5) // v ≥ 1e5 — сбой разбора счётчиков
      .sort((x, y) => y.v - x.v).slice(0, n)
      .map((p) => `${p.v}/ч | ${p.h} ч | лайки ${p.l} | ответы ${p.r} | пост ${p.id} | ${p.t}`)
      .join('\n');
  };

  window.__open = (id) => {
    const path = Object.keys(load()).find((k) => k.endsWith('/post/' + id));
    if (path) location.assign(path);
    return path ? 'открываю' : 'нет такого ID';
  };

  window.__reset = () => { localStorage.removeItem(KEY); return 'хранилище очищено'; };
})();
