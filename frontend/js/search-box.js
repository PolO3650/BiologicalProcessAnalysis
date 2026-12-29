// Search box: a text field that filters a list of elements by name and lets you choose one of them.
import { getList } from './api.js';
import { $, $$, html, KINDS, show } from './ui.js';

let boxes = 0;

export class SearchBox {
  // "place" is the element where it is drawn. The chosen element is in "chosen" as { id, name }, or null.
  constructor(place) {
    const id = `search-${boxes++}`;
    this.chosen = null;
    this.items = [];
    show(place, html`<div class="search"><label class="label" for="${id}"></label>
      <input class="field" id="${id}" type="text" role="combobox" autocomplete="off" aria-autocomplete="list" aria-expanded="false" aria-controls="${id}-list" aria-describedby="${id}-error" placeholder="Search by name">
      <div class="options-list" id="${id}-list" role="listbox" hidden></div></div>`);
    this.input = $('input', place);
    this.list = $('.options-list', place);
    this.label = $('label', place);
    this.input.addEventListener('input', () => { this.chosen = null; this.open(); });
    this.input.addEventListener('focus', () => this.open());
    this.input.addEventListener('click', () => this.open());
    this.input.addEventListener('blur', () => this.close());
    this.input.addEventListener('keydown', (event) => this.key(event));
    // "mousedown" happens before the field loses the focus, which would close the list.
    this.list.addEventListener('mousedown', (event) => {
      event.preventDefault();
      const option = event.target.closest('[role=option]');
      if (option) this.choose(this.matches[option.dataset.index]);
    });
  }

  // Loads the elements of another type, and chooses the one with that id if there is one.
  async setKind(kind, id = null) {
    this.kind = kind;
    this.chosen = null;
    this.items = [];
    this.input.value = '';
    this.label.textContent = KINDS[kind].label;
    this.input.placeholder = 'Loading…';
    let items = [];
    try {
      items = await getList(kind);
    } catch (error) {
      if (this.kind === kind) this.input.placeholder = error.message;
      throw error;
    }
    if (this.kind !== kind) return; // The type changed while it was loading.
    this.items = items;
    this.input.placeholder = 'Search by name';
    const found = items.find((item) => item.id === id);
    if (found) this.choose(found);
    else if (document.activeElement === this.input) this.open();
  }

  choose(item) {
    this.chosen = item;
    this.input.value = item.name;
    this.close();
  }

  // Typing the complete name also counts as choosing it.
  value() {
    const typed = this.input.value.trim().toLowerCase();
    if (!this.chosen && typed) {
      const found = this.items.find((item) => item.name.toLowerCase() === typed);
      if (found) this.choose(found);
    }
    return this.chosen;
  }

  open() {
    const typed = this.input.value.trim().toLowerCase();
    // With one already chosen the whole list is shown, to make changing it easier.
    this.matches = this.chosen || !typed ? this.items : this.items.filter((item) => item.name.toLowerCase().includes(typed));
    const names = new Map();
    for (const { name } of this.matches) names.set(name, (names.get(name) ?? 0) + 1);
    show(this.list, this.matches.length
      ? html`${this.matches.map((item, i) => html`<div role="option" id="${this.list.id}-${i}" data-index="${i}" aria-selected="false">${item.name}${names.get(item.name) > 1 ? html` <span class="muted small-text">${item.id}</span>` : ''}</div>`)}`
      : html`<div class="nothing">${this.items.length ? 'No matches.' : this.input.placeholder}</div>`);
    this.list.hidden = false;
    this.active = -1;
    this.input.setAttribute('aria-expanded', 'true');
    this.input.removeAttribute('aria-activedescendant');
  }

  close() {
    this.list.hidden = true;
    this.input.setAttribute('aria-expanded', 'false');
    this.input.removeAttribute('aria-activedescendant');
  }

  // Arrows to move through the list, Enter to choose and Escape to close it.
  key(event) {
    if (event.key === 'Escape') return this.close();
    if (event.key === 'Enter' && !this.list.hidden) {
      event.preventDefault(); // Enter chooses here, instead of sending the form.
      if (this.active >= 0) this.choose(this.matches[this.active]);
      else if (this.value()) this.close();
      return;
    }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    if (this.list.hidden) this.open();
    if (!this.matches.length) return;
    this.active = Math.max(0, Math.min(this.matches.length - 1, this.active + (event.key === 'ArrowDown' ? 1 : -1)));
    $$('[role=option]', this.list).forEach((option, i) => {
      option.setAttribute('aria-selected', i === this.active);
      if (i === this.active) { option.scrollIntoView({ block: 'nearest' }); this.input.setAttribute('aria-activedescendant', option.id); }
    });
  }
}

// The names of the types plus a search box for the chosen one. Used by the papers and connection pages.
export class ElementPicker {
  constructor(place, name, title, kinds, kind = kinds[0], id = null) {
    this.place = place;
    show(place, html`<div role="group" aria-label="${title}"><div class="row" style="align-items: flex-end; gap: 14px 24px">
        <div><div class="label">${title}</div><div class="options" role="radiogroup" aria-label="Type">${kinds.map((value) => html`<label><input type="radio" name="${name}" value="${value}" ${value === kind ? 'checked' : ''}>${KINDS[value].label}</label>`)}</div></div>
        <div data-search style="flex: 1 1 280px; min-width: 0"></div></div>
      <p class="error-text" role="alert"></p></div>`);
    this.search = new SearchBox($('[data-search]', place));
    this.error = $('[role=alert]', place);
    this.error.id = `${this.search.input.id}-error`;
    this.ready = this.setKind(kind, id);
    $('.options', place).addEventListener('change', (event) => { this.setKind(event.target.value); });
  }

  setKind(kind, id = null) {
    this.kind = kind;
    this.showError('');
    $$('.options input', this.place).forEach((input) => { input.checked = input.value === kind; });
    return this.search.setKind(kind, id).catch((error) => this.showError(error.message));
  }

  showError(message) {
    this.error.textContent = message;
    this.search.input.setAttribute('aria-invalid', message !== '');
  }

  // { kind, id, name }, or null (showing the error) if nothing is chosen.
  value() {
    const chosen = this.search.value();
    this.showError(chosen ? '' : `Choose ${KINDS[this.kind].a} from the list.`);
    return chosen && { kind: this.kind, ...chosen };
  }
}
