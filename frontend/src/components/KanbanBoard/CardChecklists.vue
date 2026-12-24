<template>
  <div
    v-if="summary?.count || summary?.can_add"
    ref="root"
    class="kanban-checklists"
    :class="{ 'kanban-checklists--empty': !summary.count }"
    @pointerleave="onLeave"
    @focusout="onFocusOut"
    @click.stop
    @pointerdown.stop
    @dblclick.stop
  >
    <div class="kanban-checklists-bar">
      <button
        v-if="summary.count"
        ref="trigger"
        type="button"
        class="kanban-checklists-progress"
        :class="{ 'kanban-checklists-progress--open': open }"
        :aria-label="progressLabel(summary)"
        :aria-expanded="String(open)"
        :aria-controls="open ? panelId : undefined"
        @pointerenter="scheduleOpen"
        @pointerleave="cancelOpening"
        @click="toggle"
      >
        <svg class="icon icon-sm" aria-hidden="true"><use href="#icon-clipboard" /></svg>
        <span>{{ statusText(summary.status) }}</span>
        <progress aria-hidden="true" :max="summary.total || 1" :value="summary.done" :data-status="summary.status" />
        <span>{{ countText(summary) }}</span>
        <svg class="icon icon-xs kanban-checklists-chevron" aria-hidden="true"><use href="#icon-down" /></svg>
      </button>
      <button
        v-if="summary.can_add"
        type="button"
        class="card-action-button kanban-checklists-add"
        :aria-label="__('Add Checklist')"
        :title="__('Add Checklist')"
        :disabled="busy || blocked"
        @click="addChecklist"
      >
        <svg class="icon icon-sm" aria-hidden="true"><use href="#icon-list" /></svg>
        <svg class="icon icon-xs kanban-checklists-add-mark" aria-hidden="true"><use href="#icon-add" /></svg>
      </button>
    </div>

    <Transition name="kanban-checklists-reveal">
      <div v-if="open" class="kanban-checklists-reveal">
        <div class="kanban-checklists-inner">
          <section
            :id="panelId"
            class="kanban-checklists-panel"
            :aria-label="__('Checklists')"
            :aria-busy="String(loading || busy)"
            @pointerenter="cancelClosing"
            @focusin="cancelClosing"
          >
            <p v-if="error" class="text-danger" role="alert">{{ error }}</p>
            <p v-if="loading && !details" role="status" class="text-muted">{{ __('Loading Checklists…') }}</p>
            <button v-else-if="!details" type="button" class="btn btn-default btn-xs" @click="load">
              {{ __('Retry') }}
            </button>
            <template v-if="details">
              <section v-for="list in details.lists" :key="list.checklist_key" class="kanban-checklists-list">
                <button
                  type="button"
                  class="kanban-checklists-heading"
                  :aria-expanded="String(expanded.has(list.checklist_key))"
                  @click="toggleList(list.checklist_key)"
                >
                  <svg class="icon icon-xs kanban-checklists-chevron" aria-hidden="true"><use href="#icon-down" /></svg>
                  <span>{{ list.title }}</span>
                  <span class="text-muted">{{ countText(listProgress(list.checklist_key)) }}</span>
                </button>
                <div v-if="expanded.has(list.checklist_key)" class="kanban-checklists-items">
                  <div
                    v-for="row in itemsFor(list.checklist_key)"
                    :key="row.name"
                    class="kanban-checklists-item"
                    :class="{ 'kanban-checklists-item--done': Number(row.completed) }"
                  >
                    <label class="kanban-checklists-item-toggle">
                    <input
                      type="checkbox"
                      :aria-label="row.subject || __('Checklist Item')"
                      :checked="Boolean(Number(row.completed))"
                      :disabled="!canChange('completed') || busy || blocked"
                      @change="toggleItem(row, $event.target.checked)"
                    >
                    <span :title="completionText(row)">{{ row.subject }}</span>
                    </label>
                    <button
                      v-if="canEditItems"
                      type="button"
                      class="card-action-button"
                      :aria-label="__('Edit Checklist Item')"
                      :disabled="busy || blocked"
                      @click.prevent="editItem(row)"
                    >
                      <svg class="icon icon-xs" aria-hidden="true"><use href="#icon-edit" /></svg>
                    </button>
                    <button
                      v-if="details.summary.can_edit"
                      type="button"
                      class="card-action-button"
                      :aria-label="__('Delete Checklist Item')"
                      :disabled="busy || blocked"
                      @click.prevent="removeItem(row)"
                    >
                      <svg class="icon icon-xs" aria-hidden="true"><use href="#icon-delete" /></svg>
                    </button>
                  </div>
                  <div v-if="canAddItems" class="kanban-checklists-actions">
                    <button
                      type="button"
                      class="card-action-button"
                      :aria-label="__('Add Checklist Item')"
                      :title="__('Add Checklist Item')"
                      :disabled="busy || blocked"
                      @click="editItem(null, list.checklist_key)"
                    >
                      <svg class="icon icon-sm" aria-hidden="true"><use href="#icon-add" /></svg>
                    </button>
                    <button
                      v-if="list.checklist_key === editorActionListKey"
                      type="button"
                      class="card-action-button"
                      :aria-label="__('All Checklists')"
                      :title="__('All Checklists')"
                      :disabled="busy || blocked"
                      @click="fullEditor"
                    >
                      <svg class="icon icon-sm" aria-hidden="true"><use href="#icon-list" /></svg>
                    </button>
                  </div>
                  <p v-else-if="!itemsFor(list.checklist_key).length" class="text-muted">{{ __('No Checklist Items') }}</p>
                </div>
              </section>
              <div v-if="!editorActionListKey" class="kanban-checklists-actions">
                <button
                  type="button"
                  class="card-action-button"
                  :aria-label="__('All Checklists')"
                  :title="__('All Checklists')"
                  :disabled="busy || blocked"
                  @click="fullEditor"
                >
                  <svg class="icon icon-sm" aria-hidden="true"><use href="#icon-list" /></svg>
                </button>
              </div>
            </template>
          </section>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, useId, watch } from 'vue'
import { CARD_COLLAPSE_DELAY_MS, CARD_DENSITY_ANIMATION_MS } from '../../utils/kanban'

const CHECKLIST_HOVER_DELAY_MS = 350
const props = defineProps({
  doctype: { type: String, required: true },
  name: { type: String, required: true },
  modified: { type: String, default: '' },
  value: { type: Object, required: true },
  dragging: { type: Boolean, default: false },
  blocked: { type: Boolean, default: false },
})
const emit = defineEmits(['updated', 'progress-hover'])
const __ = globalThis.__
const panelId = `kanban-checklists-${useId()}`
const root = ref(null)
const trigger = ref(null)
const open = ref(false)
const pinned = ref(false)
const busy = ref(false)
const loading = ref(false)
const details = ref(null)
const optimistic = ref(null)
const expanded = ref(new Set())
const error = ref('')
const animationDuration = `${CARD_DENSITY_ANIMATION_MS}ms`
let opening, closing, generation = 0, request = 0

const summary = computed(() => optimistic.value || details.value?.summary || props.value)
const canChange = key => details.value?.summary.can_edit
  && details.value.fields.some(field => field.fieldname === key && !field.read_only)
const canAddItems = computed(() => canChange('subject'))
const editorActionListKey = computed(() => {
  if (!canAddItems.value) return null
  return details.value.lists.findLast(list => expanded.value.has(list.checklist_key))?.checklist_key
})
const canEditItems = computed(() => details.value?.summary.can_edit
  && details.value.fields.some(field => !field.read_only && field.fieldtype !== 'Section Break'
    && field.fieldtype !== 'Column Break'))

function target() {
  return { doctype: props.doctype, name: props.name }
}

async function checklistAPI() {
  await frappe.require(['/assets/dinext_common/js/checklists.js', '/assets/dinext_common/css/checklists.css'])
  return window.dinext.checklists
}

function statusText(status) {
  if (status === 'Completed') return __('Completed', null, 'Checklist')
  if (status === 'In Progress') return __('In Progress', null, 'Checklist')
  return __('Not Started', null, 'Checklist')
}

function countText(value) {
  return __('{0}/{1}', [value.done, value.total], 'Checklist')
}

function progressLabel(value) {
  return __('Checklists: {0}, {1} completed', [statusText(value.status), countText(value)])
}

function completionText(row) {
  if (!row.completed_by || !row.completed_at) return ''
  return __('{0} · {1}', [row.completed_by, frappe.datetime.str_to_user(row.completed_at)], 'Checklist')
}

function itemsFor(key) {
  return (details.value?.items || []).filter(row => row.checklist_key === key)
}

function listProgress(key) {
  const rows = itemsFor(key)
  return { total: rows.length, done: rows.filter(row => Number(row.completed)).length }
}

function toggleList(key) {
  const keys = new Set(expanded.value)
  if (keys.has(key)) keys.delete(key)
  else keys.add(key)
  expanded.value = keys
}

function accept(result) {
  if (!details.value || !result.lists.some(list => expanded.value.has(list.checklist_key))) {
    const first = result.lists.find(list => list.status !== 'Completed') || result.lists[0]
    expanded.value = new Set(first ? [first.checklist_key] : [])
  }
  details.value = result
}

async function load() {
  const current = generation
  const id = ++request
  const document = target()
  error.value = ''
  loading.value = true
  try {
    const api = await checklistAPI()
    const result = await api.get('detail', document)
    if (current !== generation || id !== request) return null
    accept(result)
    return result
  } catch {
    if (current === generation && id === request) error.value = __('Checklists could not be loaded.')
    return null
  } finally {
    if (current === generation && id === request) loading.value = false
  }
}

function cancelOpening() {
  clearTimeout(opening)
}

function cancelClosing() {
  clearTimeout(closing)
}

function close(restoreFocus = false) {
  cancelOpening()
  cancelClosing()
  pinned.value = false
  open.value = false
  if (restoreFocus) nextTick(() => trigger.value?.focus())
}

function show() {
  if (open.value || props.dragging || props.blocked) return
  open.value = true
  if (!details.value || details.value.modified !== props.modified) void load()
}

function scheduleOpen(event) {
  emit('progress-hover')
  cancelClosing()
  if (event.pointerType === 'touch' || event.buttons || open.value || props.dragging || props.blocked) return
  cancelOpening()
  opening = setTimeout(show, CHECKLIST_HOVER_DELAY_MS)
}

function onLeave() {
  cancelOpening()
  cancelClosing()
  if (!pinned.value && !busy.value && !root.value?.contains(document.activeElement)) {
    closing = setTimeout(() => close(), CARD_COLLAPSE_DELAY_MS)
  }
}

function onFocusOut(event) {
  if (!root.value?.contains(event.relatedTarget) && !root.value?.matches(':hover')) {
    cancelClosing()
    if (!pinned.value && !busy.value) closing = setTimeout(() => close(), CARD_COLLAPSE_DELAY_MS)
  }
}

function toggle() {
  if (pinned.value) return close()
  cancelOpening()
  cancelClosing()
  show()
  pinned.value = open.value
}

function escape(event) {
  if (event.key !== 'Escape' || !open.value || event.defaultPrevented || document.querySelector('.modal.show')) return
  const hasFocus = root.value?.contains(document.activeElement)
  if (!hasFocus && !root.value?.matches(':hover')) return
  event.preventDefault()
  // Desk's global Escape shortcut blurs the active element.
  event.stopPropagation()
  close(hasFocus)
}

function publish(result) {
  accept(result)
  emit('updated', { ...target(), modified: result.modified, summary: result.summary })
}

async function mutate(change) {
  if (busy.value || props.blocked) return
  const current = generation
  const document = target()
  const previous = details.value
  if (!previous) return
  const data = {
    lists: previous.lists.map(row => ({ ...row })),
    items: previous.items.map(row => ({ ...row })),
  }
  change(data)
  busy.value = true
  cancelClosing()
  error.value = ''
  // Invalidate a background detail request before applying an optimistic answer.
  request += 1
  loading.value = false
  try {
    const api = await checklistAPI()
    optimistic.value = { ...previous.summary, ...api.progress(data.items), count: data.lists.length }
    details.value = { ...previous, ...data }
    const result = await api.save(document, previous.modified, data)
    if (current === generation) publish(result)
  } catch (failure) {
    if (current === generation) {
      details.value = previous
      error.value = __('Checklist changes could not be saved. Try again.')
      const type = failure?.responseJSON?.exc_type || failure?.exc_type
      if (type === 'TimestampMismatchError' || type === 'PermissionError') await load()
    }
    throw failure
  } finally {
    if (current === generation) {
      optimistic.value = null
      busy.value = false
    }
  }
}

async function addChecklist() {
  const current = generation
  const data = details.value || await load()
  if (!data || current !== generation) return
  try {
    const api = await checklistAPI()
    await api.addDialog(target(), data.lists.map(list => list.title), async ({ list, items }) => {
      if (current !== generation) return
      await mutate(state => {
        state.lists.push(list)
        state.items.push(...items)
      })
    })
  } catch {
    error.value = __('Checklists could not be loaded.')
    frappe.show_alert({ message: error.value, indicator: 'red' })
  }
}

function toggleItem(row, checked) {
  void mutate(data => {
    data.items.find(item => item.name === row.name).completed = Number(checked)
  }).catch(() => {})
}

async function editItem(row, key) {
  const current = generation
  pinned.value = true
  const api = await checklistAPI()
  if (current !== generation) return
  api.itemDialog(details.value.fields, row, values => {
    if (current !== generation) return
    return mutate(state => {
      if (row) {
        const index = state.items.findIndex(item => item.name === row.name)
        if (index >= 0) state.items[index] = values
      } else {
        state.items.push({ ...values, checklist_key: key })
      }
    })
  })
}

function removeItem(row) {
  const current = generation
  pinned.value = true
  frappe.confirm(__('Delete this checklist item?'), () => {
    if (current === generation) void mutate(data => {
      data.items = data.items.filter(item => item.name !== row.name)
    }).catch(() => {})
  })
}

async function fullEditor() {
  const current = generation
  pinned.value = true
  const api = await checklistAPI()
  if (current === generation) await api.openEditor(target(), details.value, result => {
    if (current === generation) publish(result)
  })
}

watch(() => [props.doctype, props.name], () => {
  generation += 1
  close()
  busy.value = false
  loading.value = false
  optimistic.value = null
  details.value = null
  expanded.value = new Set()
  error.value = ''
})
watch(() => props.modified, modified => {
  if (!details.value || details.value.modified === modified || busy.value) return
  if (open.value) void load()
  else details.value = null
})
watch(() => props.dragging, dragging => {
  if (!dragging) return
  cancelOpening()
  if (!pinned.value && !busy.value) close()
})
watch(open, visible => {
  if (visible) document.addEventListener('keydown', escape)
  else document.removeEventListener('keydown', escape)
})
onBeforeUnmount(() => {
  generation += 1
  cancelOpening()
  cancelClosing()
  document.removeEventListener('keydown', escape)
})
</script>

<style scoped>
.kanban-checklists {
  border-top: 1px solid var(--border-color);
  margin-top: var(--margin-xs);
  padding-top: var(--padding-xs);
  min-inline-size: 0;
}

.kanban-checklists--empty {
  border-top: 0;
  margin: 0;
  padding: 0;
}

.kanban-checklists-bar,
.kanban-checklists-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--margin-xs);
}

.kanban-checklists-actions .icon,
.kanban-checklists-progress .icon {
  --icon-stroke: var(--text-color);
}

.kanban-checklists-progress,
.kanban-checklists-heading {
  display: flex;
  align-items: center;
  gap: var(--margin-xs);
  min-inline-size: 0;
  flex: 1;
  text-align: start;
  background: transparent;
  border: 0;
  border-radius: var(--border-radius);
  color: var(--text-color);
  padding: var(--padding-xs);
}

.kanban-checklists-progress {
  flex-wrap: wrap;
  font-size: var(--text-sm);
  font-variant-numeric: tabular-nums;
}

.kanban-checklists-progress:hover,
.kanban-checklists-progress--open,
.kanban-checklists-heading:hover {
  background: var(--control-bg);
}

.kanban-checklists-progress:focus-visible,
.kanban-checklists-heading:focus-visible,
.kanban-checklists button:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: -2px;
}

progress {
  flex: 1;
  inline-size: 0;
  min-inline-size: 1.25rem;
  height: 0.35rem;
  appearance: none;
  background: var(--control-bg);
  border: 0;
  border-radius: var(--border-radius);
  overflow: hidden;
  --checklist-progress: var(--blue-500);
}
progress[data-status="Completed"] {
  --checklist-progress: var(--green-500);
}
progress::-webkit-progress-bar {
  background: var(--control-bg);
}
progress::-webkit-progress-value {
  background: var(--checklist-progress);
}
progress::-moz-progress-bar {
  background: var(--checklist-progress);
}

.kanban-checklists-add {
  position: relative;
  flex: none;
}
.kanban-checklists-add-mark {
  position: absolute;
  inset-inline-end: 0;
  inset-block-end: 0;
  background: var(--fg-color);
}
[aria-expanded="true"] > .kanban-checklists-chevron {
  transform: rotate(180deg);
}

.kanban-checklists-reveal {
  display: grid;
  grid-template-rows: minmax(0, 1fr);
}
.kanban-checklists-inner {
  min-block-size: 0;
  overflow: hidden;
}
.kanban-checklists-reveal-enter-active,
.kanban-checklists-reveal-leave-active {
  transition: grid-template-rows v-bind(animationDuration) ease;
}
.kanban-checklists-reveal-enter-from,
.kanban-checklists-reveal-leave-to {
  grid-template-rows: minmax(0, 0fr);
}
@media (prefers-reduced-motion: reduce) {
  .kanban-checklists-reveal-enter-active,
  .kanban-checklists-reveal-leave-active {
    transition: none;
  }
}
.kanban-checklists-panel {
  max-height: min(22rem, 45dvh);
  overflow: auto;
  overscroll-behavior: contain;
  padding: var(--padding-xs);
}
.kanban-checklists-panel p {
  white-space: normal;
  margin-block: var(--margin-xs);
}
.kanban-checklists-list {
  border-bottom: 1px solid var(--border-color);
}
.kanban-checklists-heading {
  inline-size: 100%;
  font-weight: var(--weight-semibold);
}
.kanban-checklists-heading > span:nth-child(2),
.kanban-checklists-item-toggle > span {
  flex: 1;
  overflow-wrap: anywhere;
  min-inline-size: 0;
  white-space: normal;
}
.kanban-checklists-item {
  display: flex;
  align-items: center;
  gap: var(--margin-xs);
  margin-bottom: 0;
  padding-block: calc(var(--padding-xs) / 2);
  padding-inline-start: var(--padding-xs);
  font-weight: normal;
}
.kanban-checklists-item-toggle {
  display: flex;
  align-items: center;
  flex: 1;
  gap: var(--margin-xs);
  min-inline-size: 0;
  margin: 0;
  font-weight: normal;
}
.kanban-checklists-item--done .kanban-checklists-item-toggle > span {
  text-decoration: line-through;
  color: var(--text-muted);
}
</style>
