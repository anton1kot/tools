document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('listing-form');
  if (!form) return;

  const free = document.getElementById('is-free');
  const priceFields = document.getElementById('price-fields');
  const priceInput = form.querySelector('[name="price_amount"]');
  const titleInput = form.querySelector('[name="title"]');
  const categoryInput = form.querySelector('[name="category"]');
  const unitInput = form.querySelector('[name="price_unit"]');
  const photoInput = document.getElementById('photo-input');
  const photoPreview = document.getElementById('photo-preview');
  const uploadBox = form.querySelector('.upload-box');
  const responseBox = document.getElementById('form-response');
  const submitButton = form.querySelector('button[type="submit"]');

  const previewTitle = document.getElementById('preview-title');
  const previewCategory = document.getElementById('preview-category');
  const previewDescription = document.getElementById('preview-description');
  const previewOwner = document.getElementById('preview-owner');
  const previewRoom = document.getElementById('preview-room');
  const previewContacts = document.getElementById('preview-contacts');
  const previewPrice = document.getElementById('preview-price');
  const previewDeposit = document.getElementById('preview-deposit');
  const previewDepositWrap = document.getElementById('preview-deposit-wrap');
  const previewPhotoImage = document.getElementById('preview-photo-image');
  const previewPhotoPlaceholder = document.getElementById('preview-photo-placeholder');

  let temporaryPhotoUrl = null;

  function showResponse(message, type) {
    if (!responseBox) return;
    responseBox.textContent = message;
    responseBox.className = `form-response ${type}`;
  }

  function setPreviewPhoto(src) {
    if (!previewPhotoImage || !src) return;
    previewPhotoImage.src = src;
    previewPhotoImage.hidden = false;
    if (previewPhotoPlaceholder) previewPhotoPlaceholder.hidden = true;
  }

  function updatePrice() {
    if (!free || !priceFields || !priceInput || !unitInput) return;
    priceFields.style.display = free.checked ? 'none' : 'grid';
    priceInput.required = !free.checked;

    if (previewPrice) {
      const amount = priceInput.value || '250';
      const selectedUnit = unitInput.options[unitInput.selectedIndex];
      const unit = selectedUnit ? selectedUnit.textContent.toLowerCase() : 'за сутки';
      previewPrice.textContent = free.checked
        ? 'Бесплатно'
        : `${amount} ₽ / ${unit.replace(/^за\s+/, '')}`;
    }
  }

  function updatePreview() {
    if (previewTitle) previewTitle.textContent = titleInput.value.trim() || 'Название твоей вещи';
    if (previewCategory) previewCategory.textContent = categoryInput.value || 'Категория';
    if (previewDescription) {
      previewDescription.textContent = form.elements.description.value.trim()
        || 'Здесь появится описание вещи и её состояние.';
    }
    if (previewOwner) previewOwner.textContent = form.elements.owner_name.value.trim() || 'Твоё имя или ник';
    if (previewRoom) {
      const room = form.elements.room_number.value.trim();
      previewRoom.textContent = room
        ? `Комната ${room} · выбранное общежитие`
        : 'Общежитие · комната не указана';
    }
    if (previewContacts) {
      previewContacts.textContent = form.elements.contacts.value.trim() || 'Контакты появятся здесь';
    }

    const deposit = form.elements.deposit_amount.value.trim();
    if (previewDeposit) previewDeposit.textContent = deposit ? `${deposit} ₽` : 'Не указан';
    if (previewDepositWrap) previewDepositWrap.hidden = !deposit;
    updatePrice();
  }

  function handlePhotoSelection() {
    const file = photoInput.files && photoInput.files[0];
    if (!file) return;

    const extension = file.name.split('.').pop().toLowerCase();
    const allowedExtensions = ['jpg', 'jpeg', 'png', 'webp'];
    const allowedTypes = ['image/jpeg', 'image/png', 'image/webp'];
    const typeIsValid = allowedTypes.includes(file.type) || (!file.type && allowedExtensions.includes(extension));

    if (!typeIsValid) {
      photoInput.value = '';
      showResponse('Выбери изображение JPG, PNG или WEBP.', 'error');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      photoInput.value = '';
      showResponse('Фото должно быть не больше 5 МБ. Выбери файл поменьше.', 'error');
      return;
    }

    if (temporaryPhotoUrl) URL.revokeObjectURL(temporaryPhotoUrl);
    temporaryPhotoUrl = URL.createObjectURL(file);

    if (photoPreview) {
      photoPreview.src = temporaryPhotoUrl;
      photoPreview.hidden = false;
      photoPreview.style.display = 'block';
    }
    setPreviewPhoto(temporaryPhotoUrl);

    const uploadTitle = uploadBox && uploadBox.querySelector('b');
    if (uploadTitle) uploadTitle.textContent = 'Фото выбрано — нажми, чтобы заменить';
    showResponse('Фото добавлено. Оно появится в объявлении после сохранения.', 'success');
  }

  // Live preview and image selection must work in both create and edit modes.
  form.addEventListener('input', updatePreview);
  form.addEventListener('change', updatePreview);
  if (photoInput) photoInput.addEventListener('change', handlePhotoSelection);
  updatePreview();

  const editId = form.dataset.editId;
  if (!editId) return; // New listings use a normal multipart form POST.

  const tokenKey = 'pososedstvu_owner_tokens';
  let token = '';
  try {
    token = JSON.parse(localStorage.getItem(tokenKey) || '{}')[editId] || '';
  } catch (_) {
    token = '';
  }

  if (!token) {
    showResponse('Код управления не найден в этом браузере. Открой «Мои объявления» и восстанови доступ по ID и сохранённому коду.', 'error');
    submitButton.disabled = true;
    return;
  }

  fetch(`/api/listing/${editId}`, {headers: {'X-Edit-Token': token}})
    .then(async apiResponse => {
      const data = await apiResponse.json();
      if (!apiResponse.ok) throw new Error(data.error || 'Не удалось загрузить объявление.');
      return data.item;
    })
    .then(item => {
      form.elements.title.value = item.title || '';
      form.elements.category.value = item.category || '';
      form.elements.description.value = item.description || '';
      form.elements.owner_name.value = item.owner_name || '';
      form.elements.contacts.value = item.contacts || '';
      form.elements.room_number.value = item.room_number || '';
      form.elements.is_free.checked = Boolean(item.is_free);
      form.elements.price_amount.value = item.price_amount ?? '';
      form.elements.price_unit.value = item.price_unit || 'day';
      form.elements.deposit_amount.value = item.deposit_amount ?? '';
      updatePreview();

      if (item.image_url) {
        setPreviewPhoto(item.image_url);
        if (photoPreview) {
          photoPreview.src = item.image_url;
          photoPreview.hidden = false;
          photoPreview.style.display = 'block';
        }
        const uploadTitle = uploadBox && uploadBox.querySelector('b');
        if (uploadTitle) uploadTitle.textContent = 'Текущее фото. Выбери новый файл, чтобы заменить.';
        const uploadIcon = uploadBox && uploadBox.querySelector('.upload-icon');
        if (uploadIcon) uploadIcon.style.display = 'none';
      }
    })
    .catch(error => {
      showResponse(error.message, 'error');
      submitButton.disabled = true;
    });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    submitButton.disabled = true;
    submitButton.textContent = 'Сохраняем…';

    try {
      const apiResponse = await fetch(`/api/listing/${editId}/update`, {
        method: 'POST',
        headers: {'X-Edit-Token': token},
        body: new FormData(form)
      });
      const data = await apiResponse.json();
      if (!apiResponse.ok) throw new Error(data.error || 'Не удалось сохранить изменения.');

      showResponse('Готово! Все изменения сохранены, карточка обновлена.', 'success');
      submitButton.textContent = 'Сохранено ✓';
      submitButton.disabled = false;
    } catch (error) {
      showResponse(error.message, 'error');
      submitButton.disabled = false;
      submitButton.textContent = 'Сохранить изменения →';
    }
  });

  const deleteButton = document.getElementById('delete-listing-button');
  deleteButton?.addEventListener('click', async () => {
    if (!window.confirm('Удалить это объявление и его фотографию? Восстановить публикацию будет нельзя.')) return;
    deleteButton.disabled = true;
    deleteButton.textContent = 'Удаляем…';
    try {
      const apiResponse = await fetch(`/api/listing/${editId}/delete`, {
        method: 'POST',
        headers: {'X-Edit-Token': token}
      });
      const data = await apiResponse.json();
      if (!apiResponse.ok) throw new Error(data.error || 'Не удалось удалить объявление.');

      const tokens = JSON.parse(localStorage.getItem(tokenKey) || '{}');
      delete tokens[editId];
      localStorage.setItem(tokenKey, JSON.stringify(tokens));
      window.location.href = '/my-listings';
    } catch (error) {
      showResponse(error.message, 'error');
      deleteButton.disabled = false;
      deleteButton.textContent = 'Удалить объявление';
    }
  });
});
