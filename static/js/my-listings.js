document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('my-listings-root');
  const restoreForm = document.getElementById('restore-form');
  const restoreResponse = document.getElementById('restore-response');
  const tokenKey = 'pososedstvu_owner_tokens';
  const getTokens = () => { try { return JSON.parse(localStorage.getItem(tokenKey) || '{}'); } catch (_) { return {}; } };
  const saveTokens = tokens => localStorage.setItem(tokenKey, JSON.stringify(tokens));
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const price = item => item.is_free ? 'Бесплатно' : `${Number(item.price_amount || 0).toLocaleString('ru-RU')} ₽ ${item.price_unit_label || ''}`;

  async function loadItems() {
    const tokens = getTokens();
    if (!Object.keys(tokens).length) { renderEmpty(); return; }
    root.innerHTML = '<div class="loading-state"><span class="loader"></span><b>Проверяем твои объявления…</b></div>';
    try {
      const response = await fetch('/api/my-listings', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({tokens})});
      const data = await response.json();
      const validIds = new Set((data.items || []).map(x => String(x.id)));
      Object.keys(tokens).forEach(id => { if (!validIds.has(id)) delete tokens[id]; });
      saveTokens(tokens);
      if (!data.items?.length) { renderEmpty(); return; }
      root.innerHTML = `<div class="my-list-grid">${data.items.map(item => `
        <article class="my-item" data-id="${item.id}">
          <div class="my-item-photo">${item.image_url ? `<img src="${esc(item.image_url)}" alt="">` : '✳'}</div>
          <div class="my-item-main"><span class="my-item-title">${esc(item.title)}</span>
            <div class="my-item-meta">${esc(item.dormitory)} · ${esc(item.category)} · ${esc(price(item))}</div>
            <span class="status-pill ${item.status === 'paused' ? 'paused' : ''}">${item.status === 'paused' ? 'На паузе' : 'Опубликовано'}</span>
            <div class="my-item-actions"><a class="mini-action primary" href="${item.edit_url}">Редактировать</a><button class="mini-action toggle-status" data-status="${item.status === 'active' ? 'paused' : 'active'}">${item.status === 'active' ? 'Приостановить' : 'Опубликовать'}</button><button class="mini-action danger delete-listing" type="button">Удалить</button></div>
          </div>
        </article>`).join('')}</div>`;
      root.querySelectorAll('.toggle-status').forEach(button => button.addEventListener('click', async () => {
        const card = button.closest('[data-id]'); const id = card.dataset.id; const nextStatus = button.dataset.status;
        button.disabled = true;
        try {
          const response = await fetch(`/api/listing/${id}/status`, {method:'POST', headers:{'Content-Type':'application/json','X-Edit-Token':tokens[id]}, body:JSON.stringify({status:nextStatus})});
          const data = await response.json(); if (!response.ok) throw new Error(data.error || 'Не удалось изменить статус.');
          loadItems();
        } catch (error) { button.disabled = false; button.textContent = error.message; }
      }));
      root.querySelectorAll('.delete-listing').forEach(button => button.addEventListener('click', async () => {
        const card = button.closest('[data-id]');
        const id = card.dataset.id;
        const title = card.querySelector('.my-item-title')?.textContent || 'это объявление';
        if (!window.confirm(`Удалить «${title}»? Объявление и его фото будут удалены без возможности восстановления.`)) return;
        button.disabled = true;
        button.textContent = 'Удаляем…';
        try {
          const response = await fetch(`/api/listing/${id}/delete`, {method:'POST', headers:{'X-Edit-Token':tokens[id]}});
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || 'Не удалось удалить объявление.');
          delete tokens[id];
          saveTokens(tokens);
          loadItems();
        } catch (error) {
          button.disabled = false;
          button.textContent = error.message;
        }
      }));
    } catch (_) { root.innerHTML = '<div class="my-empty"><span>!</span><h3>Не удалось загрузить полку</h3><p>Проверь подключение к интернету и обнови страницу.</p><button class="mini-action" id="reload-my">Попробовать ещё раз</button></div>'; root.querySelector('#reload-my')?.addEventListener('click', loadItems); }
  }
  function renderEmpty() {
    root.innerHTML = '<div class="my-empty"><span>✳</span><h3>Полка пока пустая</h3><p>Создай первое объявление — оно появится здесь автоматически. Без регистрации и без магии (ну, почти).</p><a class="btn btn-yellow" href="/listing/new">Разместить вещь →</a></div>';
  }
  restoreForm.addEventListener('submit', async event => {
    event.preventDefault(); restoreResponse.textContent = 'Проверяем код…';
    const id = restoreForm.elements.id.value.trim(); const token = restoreForm.elements.token.value.trim();
    try {
      const response = await fetch('/api/my-listings', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({tokens:{[id]:token}})});
      const data = await response.json();
      if (!response.ok || !data.items?.length) throw new Error('Не получилось найти объявление. Проверь ID и код.');
      const tokens = getTokens(); tokens[id] = token; saveTokens(tokens); restoreForm.reset(); restoreResponse.textContent = 'Доступ восстановлен ✓'; loadItems();
    } catch (error) { restoreResponse.textContent = error.message; }
  });
  loadItems();
});
