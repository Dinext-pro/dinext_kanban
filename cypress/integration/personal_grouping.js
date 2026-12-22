import { useKanbanFixture } from '../support/commands'

describe('Personal Kanban grouping', () => {
  const data = useKanbanFixture()
  const control = '.dinext-kanban-groupby-control:visible'
  const api = 'dinext_kanban.api.'
  const second = () => data.second || data.prefix + ' second'
  const board = () => cy.call('frappe.client.get', { doctype: 'Kanban Board', name: second() }).its('message')

  function login(role) {
    cy.request({
      method: 'POST',
      url: '/api/method/login',
      body: { usr: data[role], pwd: data.password },
      log: false,
    })
  }

  function logout() {
    cy.call('logout')
    cy.clearCookies()
    cy.clearLocalStorage()
  }

  function open(theme) {
    cy.visit('/app/task/view/kanban/' + encodeURIComponent(second()))
    cy.get(control).should('be.visible')
    cy.window().then(win => win.frappe.ui.set_theme(theme))
    cy.get('html').should('have.attr', 'data-theme', theme)
  }

  function select(field) {
    cy.get(control).find('.active').should('have.attr', 'data-value', '__assign')
    cy.intercept('POST', '**/api/method/' + api + 'set_personal_grouping*').as('save')
    cy.get(control).find('button').click()
    cy.get(control).find('[data-value="' + field + '"]').click()
    cy.wait('@save').its('response.body.message.field').should('equal', field)
  }

  function verify(field, label) {
    cy.get(control).find('.dropdown-text').should('have.text', label)
    cy.get(control).find('.active').should('have.attr', 'data-value', field)
    cy.window().its('__dinextKanbanStore.state.config.swimlane_field').should('equal', field)
    cy.call(api + 'get_personal_grouping', { board_name: data.board })
      .its('message.field').should('equal', '')
    cy.call(api + 'get_personal_grouping', { board_name: data.private }, 403)
    cy.call(api + 'set_personal_grouping', { board_name: data.private, swimlane_field: field }, 403)
  }

  function visibleCards() {
    cy.get(`[data-card-name="${data.visible}"]`).should('be.visible')
    cy.get(`[data-card-name="${data.hidden}"]`).should('not.exist')
  }

  it('keeps two choices after logout without changing shared settings or visible cards', () => {
    let snapshot
    login('writer')
    // Only the ephemeral CI fixture needs a second board.
    if (!data.second) {
      cy.visit('/app')
      cy.call('frappe.client.insert', { doc: {
        doctype: 'Kanban Board',
        kanban_board_name: second(),
        reference_doctype: 'Task',
        field_name: 'status',
        custom_swimlane_field: '__assign',
        columns: ['Open', 'Working'].map(column_name => ({ column_name })),
        fields: '["subject"]',
        filters: JSON.stringify([['Task', 'subject', 'like', data.prefix + '%']]),
      } })
    }
    open('dark')
    board().then(doc => {
      snapshot = [doc.modified, doc.custom_swimlane_field, doc.filters]
    })
    select('')
    verify('', 'No Grouping')
    logout()

    login('reader')
    cy.viewport(390, 844)
    open('light')
    select('priority')
    verify('priority', 'Приоритет')
    logout()

    login('writer')
    cy.viewport(1440, 900)
    open('dark')
    verify('', 'No Grouping')
    visibleCards()
    cy.screenshot('no-grouping-en', { capture: 'viewport' })
    logout()

    login('reader')
    cy.viewport(390, 844)
    open('light')
    verify('priority', 'Приоритет')
    cy.get('.swimlane-lane[data-lane-key="Low"] .swimlane-lane-sticky').first().then(button => {
      if (button.attr('aria-expanded') === 'false') cy.wrap(button).click()
    })
    visibleCards()
    cy.call(api + 'move_card_to_cell', {
      board_name: second(), name: data.visible, from_lane: 'Low', to_lane: 'High',
    }, 403)
    cy.screenshot('priority-ru-390', { capture: 'viewport' })
    board().then(doc => {
      expect([doc.modified, doc.custom_swimlane_field, doc.filters]).to.deep.equal(snapshot)
    })
  })

  it('loads a moved card when the reordered lane is opened after reload', () => {
    login('writer')
    cy.visit('/app/task/view/kanban/' + encodeURIComponent(data.board))
    cy.get(control).should('be.visible')
    const board_name = data.board
    const name = data.visible
    cy.call(api + 'set_personal_grouping', { board_name, swimlane_field: 'priority' })
    cy.call(api + 'move_card_to_cell', { board_name, name, from_lane: 'Low', to_lane: 'High' })
      .its('message.priority').should('equal', 'High')
    cy.reload()
    cy.get(control).find('.dropdown-text').should('have.text', 'Priority')
    cy.get('.swimlane-lane').first().should('have.attr', 'data-lane-key', 'High')
    cy.get('.swimlane-lane[data-lane-key="High"] .swimlane-lane-sticky')
      .first().focus().type('{enter}')
    visibleCards()
    cy.get(`.swimlane-lane[data-lane-key="High"] [data-card-name="${name}"]`).should('be.visible')
    cy.call(api + 'move_card_to_cell', { board_name, name, from_lane: 'High', to_lane: 'Low' })
    cy.call(api + 'set_personal_grouping', { board_name, swimlane_field: '' })
  })
})
