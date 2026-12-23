import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import CardChecklists from './CardChecklists.vue'

const empty = { count: 0, done: 0, total: 0, status: 'Not Started', can_add: true, can_edit: true }
const partial = { ...empty, count: 2, done: 1, total: 2, status: 'In Progress' }
const data = () => ({
  summary: { ...partial },
  modified: '2026-12-23 10:00:00.000000',
  lists: [
    { checklist_key: 'docs', title: 'Documents', status: 'In Progress' },
    { checklist_key: 'access', title: 'Access', status: 'Completed' },
  ],
  items: [
    { name: 'a', checklist_key: 'docs', subject: 'Sign acceptance', completed: 0 },
    { name: 'b', checklist_key: 'access', subject: 'Send access', completed: 1 },
  ],
  fields: [
    { fieldname: 'subject', fieldtype: 'Small Text', read_only: 0 },
    { fieldname: 'completed', fieldtype: 'Check', read_only: 0 },
  ],
})

let api, rendered

function card(value = partial, overrides = {}) {
  const wrapper = mount(CardChecklists, {
    attachTo: document.body,
    props: { doctype: 'Task', name: 'QA-001', modified: data().modified, value, ...overrides },
  })
  rendered.push(wrapper)
  return wrapper
}

const trigger = wrapper => wrapper.get('.kanban-checklists-progress')
const panel = wrapper => wrapper.find('.kanban-checklists-panel')

async function reveal(wrapper) {
  await trigger(wrapper).trigger('click')
  await flushPromises()
}

beforeEach(() => {
  rendered = []
  api = {
    get: vi.fn().mockImplementation(() => Promise.resolve(data())),
    save: vi.fn().mockImplementation((target, modified, value) => {
      const summary = progress(value.items)
      return Promise.resolve({ ...data(), ...value, modified: '2026-12-23 10:00:01.000000',
        summary: { ...partial, ...summary, count: value.lists.length } })
    }),
    progress,
    addDialog: vi.fn(),
    itemDialog: vi.fn(),
    openEditor: vi.fn(),
  }
  vi.stubGlobal('dinext', { checklists: api })
  frappe.require = vi.fn().mockResolvedValue()
  frappe.confirm = vi.fn((_message, yes) => yes())
})

afterEach(() => {
  for (const wrapper of rendered) wrapper.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function progress(items) {
  const done = items.filter(item => item.completed).length
  return { done, total: items.length, status: done === items.length ? 'Completed' : 'In Progress' }
}

describe('Kanban checklist controls', () => {
  it('shows the add action independently of the progress row on an empty record', () => {
    const wrapper = card(empty)
    expect(wrapper.find('.kanban-checklists-add').exists()).toBe(true)
    expect(wrapper.find('.kanban-checklists-progress').exists()).toBe(false)
  })

  it('shows a text status and the exact progress values without loading the items', () => {
    const wrapper = card()
    expect(trigger(wrapper).text()).toContain('In Progress')
    expect(wrapper.get('progress').attributes()).toMatchObject({ max: '2', value: '1' })
    expect(api.get).not.toHaveBeenCalled()
  })

  it('opens after hovering progress and cancels a short hover', async () => {
    vi.useFakeTimers()
    const wrapper = card()
    await trigger(wrapper).trigger('pointerenter')
    await vi.advanceTimersByTimeAsync(200)
    await trigger(wrapper).trigger('pointerleave')
    await vi.advanceTimersByTimeAsync(500)
    expect(panel(wrapper).exists()).toBe(false)
    await trigger(wrapper).trigger('pointerenter')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()
    expect(panel(wrapper).exists()).toBe(true)
    expect(api.get).toHaveBeenCalledExactlyOnceWith('detail', { doctype: 'Task', name: 'QA-001' })
  })

  it('stays visible while entering its in-flow region and closes after leaving', async () => {
    vi.useFakeTimers()
    const wrapper = card()
    await trigger(wrapper).trigger('pointerenter')
    await vi.advanceTimersByTimeAsync(350)
    await flushPromises()
    await trigger(wrapper).trigger('pointerleave')
    await panel(wrapper).trigger('pointerenter')
    await vi.advanceTimersByTimeAsync(400)
    expect(panel(wrapper).exists()).toBe(true)
    await wrapper.get('.kanban-checklists').trigger('pointerleave')
    await vi.advanceTimersByTimeAsync(300)
    expect(panel(wrapper).exists()).toBe(false)
  })

  it('keeps click-pinned content open and restores focus on Escape', async () => {
    vi.useFakeTimers()
    const wrapper = card()
    await reveal(wrapper)
    await wrapper.get('.kanban-checklists').trigger('pointerleave')
    await vi.advanceTimersByTimeAsync(1000)
    const deskShortcut = vi.fn(() => document.activeElement.blur())
    window.addEventListener('keydown', deskShortcut)
    try {
      const checkbox = panel(wrapper).get('input').element
      checkbox.focus()
      checkbox.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
      await flushPromises()
      expect(panel(wrapper).exists()).toBe(false)
      expect(document.activeElement).toBe(trigger(wrapper).element)
      expect(deskShortcut).not.toHaveBeenCalled()
    } finally {
      window.removeEventListener('keydown', deskShortcut)
    }
  })

  it('blocks hover during drag and opens again after drag ends', async () => {
    vi.useFakeTimers()
    const wrapper = card(partial, { dragging: true })
    await trigger(wrapper).trigger('pointerenter')
    await vi.advanceTimersByTimeAsync(500)
    expect(panel(wrapper).exists()).toBe(false)
    await wrapper.setProps({ dragging: false })
    await trigger(wrapper).trigger('pointerenter')
    await vi.advanceTimersByTimeAsync(350)
    expect(panel(wrapper).exists()).toBe(true)
  })

  it('opens the first unfinished list and lets the user open a second section', async () => {
    const wrapper = card()
    await reveal(wrapper)
    expect(panel(wrapper).text()).toContain('Sign acceptance')
    expect(panel(wrapper).text()).not.toContain('Send access')
    await wrapper.findAll('.kanban-checklists-heading')[1].trigger('click')
    expect(panel(wrapper).text()).toContain('Send access')
    const addItem = 'button[aria-label="Add Checklist Item"]'
    const fullEditor = 'button[aria-label="All Checklists"]'
    const [firstList, secondList] = panel(wrapper).findAll('.kanban-checklists-list')
    expect(firstList.find(addItem).exists()).toBe(true)
    expect(firstList.find(fullEditor).exists()).toBe(false)
    expect(secondList.get(addItem).element.parentElement).toBe(secondList.get(fullEditor).element.parentElement)
    await secondList.get(addItem).trigger('click')
    await flushPromises()
    await api.itemDialog.mock.calls[0][2]({ subject: 'Grant access' })
    expect(api.save.mock.calls[0][2].items.at(-1)).toMatchObject({
      checklist_key: 'access', subject: 'Grant access',
    })
    for (const heading of wrapper.findAll('.kanban-checklists-heading')) await heading.trigger('click')
    expect(panel(wrapper).find(addItem).exists()).toBe(false)
    expect(panel(wrapper).findAll(fullEditor)).toHaveLength(1)
  })

  it('saves a completion immediately and emits the accepted version', async () => {
    const wrapper = card()
    await reveal(wrapper)
    await panel(wrapper).get('input').setValue(true)
    await flushPromises()
    expect(trigger(wrapper).text()).toContain('Completed')
    expect(wrapper.emitted('updated')[0][0]).toMatchObject({
      doctype: 'Task', name: 'QA-001', summary: { done: 2, total: 2 },
    })
  })

  it('restores the previous progress when a save fails', async () => {
    const wrapper = card()
    await reveal(wrapper)
    api.save.mockRejectedValueOnce(new Error('network lost'))
    await panel(wrapper).get('input').setValue(true)
    await flushPromises()
    expect(trigger(wrapper).text()).toContain('1/2')
    expect(panel(wrapper).get('input').element.checked).toBe(false)
    expect(panel(wrapper).get('[role="alert"]').text()).toBeTruthy()
  })

  it('does not apply a detail response after the virtualized card is reused', async () => {
    let respond
    api.get.mockReturnValueOnce(new Promise(resolve => { respond = resolve }))
    const wrapper = card()
    await trigger(wrapper).trigger('click')
    await flushPromises()
    await wrapper.setProps({ name: 'QA-002', value: empty })
    respond(data())
    await flushPromises()
    expect(panel(wrapper).exists()).toBe(false)
    expect(wrapper.find('.kanban-checklists-progress').exists()).toBe(false)
  })

  it('shows rows in read-only mode without edit controls', async () => {
    const readonly = { ...partial, can_edit: false, can_add: false }
    api.get.mockResolvedValueOnce({ ...data(), summary: readonly })
    const wrapper = card(readonly)
    await reveal(wrapper)
    expect(wrapper.find('.kanban-checklists-add').exists()).toBe(false)
    expect(panel(wrapper).get('input').element.disabled).toBe(true)
    expect(panel(wrapper).find('button[aria-label="Edit Checklist Item"]').exists()).toBe(false)
    expect(panel(wrapper).find('button[aria-label="Add Checklist Item"]').exists()).toBe(false)
    await panel(wrapper).get('button[aria-label="All Checklists"]').trigger('click')
    await flushPromises()
    expect(api.openEditor).toHaveBeenCalledOnce()
  })

  it('uses the same editor for row text and metadata', async () => {
    const wrapper = card()
    await reveal(wrapper)
    await panel(wrapper).get('button[aria-label="Edit Checklist Item"]').trigger('click')
    await flushPromises()
    const [fields, item, submit] = api.itemDialog.mock.calls[0]
    expect(fields.map(field => field.fieldname)).toEqual(['subject', 'completed'])
    await submit({ ...item, subject: 'Updated acceptance' })
    await flushPromises()
    expect(panel(wrapper).text()).toContain('Updated acceptance')
  })
})
