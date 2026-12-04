const stage = document.querySelector('#stage');
const createForm = document.querySelector('#createModal');
const detail = document.querySelector('#modal');
const roomField = document.querySelector('#selectedRoom');
const launch = document.querySelector('#launchMeetBtn');
const createError = document.querySelector('#createError');
let lastTrigger;
let detailRequest;

function setModal(name, trigger) {
  stage.classList.toggle('open-detail', name === 'detail');
  stage.classList.toggle('open-create', name === 'create');
  detail.hidden = name !== 'detail';
  if (createForm) createForm.hidden = name !== 'create';
  stage.querySelectorAll('header, nav, main').forEach(element => { element.inert = Boolean(name); });
  if (name) {
    lastTrigger = trigger;
    document.querySelector(name === 'create' ? '#newTitle' : '#closeDetail').focus();
  } else {
    lastTrigger?.focus();
    const params = new URLSearchParams(location.search);
    if (params.has('meet') || params.has('friend')) history.replaceState(null, '', location.pathname);
  }
}

function selectRoom(room) {
  roomField.value = room;
  document.querySelector('#summaryRoomName').textContent = room || 'Belum dipilih';
  launch.disabled = !room;
  document.querySelectorAll('#roomScrollBox [data-room]').forEach(button => {
    const selected = button.dataset.room === room;
    button.classList.toggle('selected', selected);
    button.setAttribute('aria-pressed', selected);
  });
}

function connectRoomFilters(filters, target, picker = false) {
  let pending;
  const read = () => ({
    date: filters.querySelector('select[name="date"]').value,
    window: filters.querySelector('input[name="window"]:checked').value,
    building: filters.querySelector('input[name="building"]:checked').value,
  });

  async function refresh(preselected = '') {
    pending?.abort();
    const request = new AbortController();
    pending = request;
    const query = new URLSearchParams({ ...read(), picker: picker ? '1' : '0' });
    if (picker) {
      selectRoom('');
      document.querySelector('#availCount').textContent = '';
    }
    target.textContent = 'Loading rooms…';
    try {
      const response = await fetch(`${stage.dataset.roomOptions}?${query}`, { signal: request.signal });
      if (!response.ok) throw new Error('Room lookup failed');
      const html = await response.text();
      if (request.signal.aborted) return;
      target.innerHTML = html;
      if (picker) {
        const available = target.querySelector('[data-available]').dataset.available;
        document.querySelector('#availCount').textContent = `${available} available`;
        const button = [...target.querySelectorAll('[data-room]:enabled')].find(item => item.dataset.room === preselected);
        if (button) selectRoom(preselected);
      }
    } catch (error) {
      if (!request.signal.aborted) {
        target.textContent = 'Couldn’t load rooms. ';
        const retry = document.createElement('button');
        retry.type = 'button';
        retry.className = 'mini-pill';
        retry.textContent = 'Retry';
        retry.addEventListener('click', () => refresh(preselected));
        target.append(retry);
      }
    }
  }

  filters.addEventListener('change', () => refresh(picker ? roomField.value : ''));
  return {
    read,
    refresh,
    set(values) {
      filters.querySelector('select').value = values.date;
      filters.querySelectorAll('input[type="radio"]').forEach(input => { input.checked = input.value === values[input.name]; });
    },
  };
}

let picker;
function openCreate(trigger, slot, preselected = '') {
  createError.hidden = true;
  if (slot) picker.set(slot);
  detailRequest?.abort();
  setModal('create', trigger);
  picker.refresh(preselected);
}

const directory = document.querySelector('#directoryFilters');
if (directory) {
  const grid = document.querySelector('#roomsGrid');
  const filters = connectRoomFilters(directory, grid);
  filters.refresh();
  grid.addEventListener('click', event => {
    const button = event.target.closest('[data-room-book]');
    if (button) openCreate(button, filters.read(), button.dataset.roomBook);
  });

  // Search rooms by name; reapplied whenever the grid is reloaded for another day, time or area.
  const search = document.querySelector('#room-search');
  const noResults = document.querySelector('#room-no-results');
  const applySearch = () => {
    const query = search.value.trim().toLowerCase();
    const cards = [...grid.querySelectorAll('[data-name]')];
    cards.forEach(card => { card.hidden = Boolean(query) && !card.dataset.name.includes(query); });
    noResults.hidden = !query || !cards.length || cards.some(card => !card.hidden);
  };
  search.addEventListener('input', applySearch);
  new MutationObserver(applySearch).observe(grid, { childList: true });
}

if (createForm) {
  const roomList = document.querySelector('#roomScrollBox');
  picker = connectRoomFilters(document.querySelector('#createFilters'), roomList, true);
  roomList.addEventListener('click', event => {
    const button = event.target.closest('[data-room]:enabled');
    if (button) {
      createError.hidden = true;
      selectRoom(button.dataset.room);
    }
  });
  document.querySelector('#openCreateCard')?.addEventListener('click', event => openCreate(event.currentTarget));
  document.querySelector('#closeCreateBtn').addEventListener('click', () => setModal());
  createForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (launch.disabled) return;
    launch.disabled = true;
    createError.hidden = true;
    try {
      const response = await fetch(createForm.action, { method: 'POST', body: new FormData(createForm) });
      if (response.redirected) {
        location.assign(response.url);
        return;
      }
      const result = await response.json();
      if (!response.ok) {
        createError.textContent = result.error;
        createError.hidden = false;
        if (response.status === 409) await picker.refresh();
        return;
      }
      location.assign(result.url);
    } catch (error) {
      createError.textContent = 'Couldn’t start the meet. Please try again.';
      createError.hidden = false;
    } finally {
      launch.disabled = !roomField.value;
    }
  });
}

document.querySelector('#grid')?.addEventListener('click', async event => {
  const card = event.target.closest('[data-detail-url]');
  if (!card || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  detailRequest?.abort();
  const request = new AbortController();
  detailRequest = request;
  try {
    const query = new URLSearchParams({ page: stage.dataset.page });
    const response = await fetch(`${card.dataset.detailUrl}?${query}`, { signal: request.signal });
    if (!response.ok) throw new Error('Meet lookup failed');
    const html = await response.text();
    if (!request.signal.aborted) {
      document.querySelector('#detailContent').innerHTML = html;
      setModal('detail', card);
      history.replaceState(null, '', card.href);
    }
  } catch (error) {
    if (!request.signal.aborted) location.assign(card.href);
  }
});

document.querySelector('#closeDetail').addEventListener('click', event => {
  event.preventDefault();
  setModal();
});
document.querySelector('#scrim').addEventListener('click', () => setModal());
document.addEventListener('keydown', event => {
  const modal = createForm && !createForm.hidden ? createForm : detail;
  if (modal.hidden) return;
  if (event.key === 'Escape') setModal();
  if (event.key === 'Tab') {
    const focusable = [...modal.querySelectorAll('a[href], button:enabled, input:enabled, select:enabled')]
      .filter(element => element.tabIndex >= 0 && element.type !== 'hidden' && (element.type !== 'radio' || element.checked));
    const first = focusable[0];
    const last = focusable.at(-1);
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
});
document.addEventListener('submit', event => {
  const prompt = event.target.dataset?.confirm;
  if (prompt && !window.confirm(prompt)) event.preventDefault();
});
if (!detail.hidden) setModal('detail');

const query = document.querySelector('#meet-search');
function filterMeets() {
  const cards = [...document.querySelectorAll('[data-detail-url]')];
  for (const card of cards) {
    card.hidden = !card.textContent.toLowerCase().includes(query.value.trim().toLowerCase()) ||
      (document.querySelector('#my-meets')?.checked && !card.classList.contains('mine'));
  }
  document.querySelector('#no-results').hidden = !cards.length || cards.some(card => !card.hidden);
}
query?.addEventListener('input', filterMeets);
document.querySelector('#my-meets')?.addEventListener('change', filterMeets);

const copyBtn = document.querySelector('[data-copy-handle]');
copyBtn?.addEventListener('click', async () => {
  const handle = copyBtn.dataset.copyHandle;
  const original = copyBtn.textContent;
  try {
    await navigator.clipboard.writeText(handle);
    copyBtn.textContent = 'Tersalin!';
    setTimeout(() => { copyBtn.textContent = original; }, 1600);
  } catch {
    const input = document.querySelector('#friend-handle');
    if (input) {
      input.value = handle;
      input.select();
    }
  }
});

const friendSearch = document.querySelector('#friend-search');
const friendTabs = [...document.querySelectorAll('[data-friend-tab]')];
const friendStateFilters = [...document.querySelectorAll('[data-friend-state-filter]')];
let activeFriendTab = 'all';
let activeFriendState = 'all';

function filterFriends() {
  const cards = [...document.querySelectorAll('[data-friend-group]')];
  if (!cards.length) return;
  const term = (friendSearch?.value || '').trim().toLowerCase();
  for (const card of cards) {
    const matchesTab = activeFriendTab === 'all' || card.dataset.friendGroup === activeFriendTab;
    const matchesState = activeFriendState === 'all' ||
      card.dataset.friendState === activeFriendState ||
      (activeFriendState === 'meet' && card.dataset.inMeet === '1');
    const matchesText = !term || card.textContent.toLowerCase().includes(term);
    card.hidden = !(matchesTab && matchesState && matchesText);
  }
  document.querySelectorAll('[data-friend-section]').forEach(section => {
    const hasVisible = [...section.querySelectorAll('[data-friend-group]')].some(card => !card.hidden);
    section.hidden = !hasVisible;
  });
  const emptyNotice = document.querySelector('#friend-empty-filter');
  if (emptyNotice) emptyNotice.hidden = cards.some(card => !card.hidden);
}

friendSearch?.addEventListener('input', filterFriends);
friendTabs.forEach(tab => {
  tab.addEventListener('click', () => {
    activeFriendTab = tab.dataset.friendTab;
    friendTabs.forEach(item => {
      const selected = item === tab;
      item.classList.toggle('active', selected);
      item.setAttribute('aria-selected', selected);
    });
    filterFriends();
  });
});
friendStateFilters.forEach(pill => {
  pill.addEventListener('click', () => {
    activeFriendState = pill.dataset.friendStateFilter;
    friendStateFilters.forEach(item => item.classList.toggle('active', item === pill));
    filterFriends();
  });
});

async function openFriendProfile(card) {
  const url = card?.dataset?.friendProfileUrl;
  const fallbackHref = card?.dataset?.friendHref;
  if (!url) return;
  detailRequest?.abort();
  const request = new AbortController();
  detailRequest = request;
  try {
    const response = await fetch(url, { signal: request.signal });
    if (!response.ok) throw new Error('Friend profile lookup failed');
    const html = await response.text();
    if (!request.signal.aborted) {
      document.querySelector('#detailContent').innerHTML = html;
      setModal('detail', card);
      if (fallbackHref) history.replaceState(null, '', fallbackHref);
    }
  } catch (error) {
    if (!request.signal.aborted && fallbackHref) location.assign(fallbackHref);
  }
}

let lastPrefilledTitle = '';
function handleInviteFriend(inviteBtn) {
  if (!inviteBtn || !createForm) return;
  const titleInput = document.querySelector('#newTitle');
  if (titleInput && (!titleInput.value.trim() || titleInput.value === lastPrefilledTitle)) {
    lastPrefilledTitle = `Nongkee bareng ${inviteBtn.dataset.inviteFriend}`;
    titleInput.value = lastPrefilledTitle;
  }
  openCreate(inviteBtn);
}

document.querySelector('.friends-panel')?.addEventListener('click', event => {
  const inviteBtn = event.target.closest('[data-invite-friend]');
  if (inviteBtn) {
    handleInviteFriend(inviteBtn);
    return;
  }
  const openLink = event.target.closest('[data-open-friend-profile]');
  if (openLink && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    openFriendProfile(openLink.closest('[data-friend-profile-url]'));
    return;
  }
  if (event.target.closest('a, button, form, input')) return;
  const card = event.target.closest('[data-friend-profile-url]');
  if (card) openFriendProfile(card);
});

detail?.addEventListener('click', async event => {
  const inviteBtn = event.target.closest('[data-invite-friend]');
  if (inviteBtn) {
    handleInviteFriend(inviteBtn);
    return;
  }
  const copyTextBtn = event.target.closest('[data-copy-text]');
  if (copyTextBtn) {
    const value = copyTextBtn.dataset.copyText;
    const original = copyTextBtn.textContent;
    try {
      await navigator.clipboard.writeText(value);
      copyTextBtn.textContent = 'Tersalin!';
      setTimeout(() => { copyTextBtn.textContent = original; }, 1600);
    } catch {}
  }
});
