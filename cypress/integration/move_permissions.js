import { useKanbanFixture } from '../support/commands'

describe('Kanban move permissions', () => {
  const data = useKanbanFixture()
  const boardPath = (board) => '/app/task/view/kanban/' + encodeURIComponent(board)
  const card = () => cy.get(`[data-card-name="${data.visible}"]:visible`).first()
  const options = 'dinext_kanban.api.get_move_options'

  function openBoard(role) {
    cy.login(data[role], data.password)
    cy.intercept('POST', '**/api/method/' + options + '*').as('options')
    cy.visit(boardPath(data.board))
    cy.wait('@options').then(({ response }) => {
      expect(response.statusCode).to.equal(200)
      expect(response.body._server_messages).to.be.undefined
      expect(response.body.message[data.visible].can_drag).to.equal(role === 'writer')
    })
    card().should('contain.text', data.prefix)
    cy.get('.modal:visible .msgprint').should('not.exist')
  }

  it('opens a read-only card without warning and refuses both direct moves', () => {
    openBoard('reader')
    card().find('.compact-move-menu, .drag-handle').should('not.exist')
    cy.screenshot('kanban-reader', { capture: 'viewport' })
    const args = { board_name: data.board, name: data.visible }
    cy.call('dinext_kanban.api.move_card', { ...args, value: 'Working' }, 403)
    cy.call('dinext_kanban.api.move_card_to_cell', { ...args, to_column: 'Working' }, 403)
    cy.call('frappe.client.get', { doctype: 'Task', name: data.visible })
      .its('message.status').should('eq', 'Open')
    card().dblclick()
    cy.location('pathname').should('eq', '/app/task/' + data.visible)
    cy.get('.form-layout:visible').should('exist')
    cy.get('.modal:visible .msgprint').should('not.exist')
  })

  it('persists a permitted move and rejects a status outside this board', () => {
    openBoard('writer')
    cy.intercept('POST', '**/api/method/dinext_kanban.api.move_card*').as('move')
    card().find('.compact-move-menu button').click()
    cy.get('.move-card-menu:visible button').should('have.length', 1).and('contain.text', 'Working').click()
    cy.wait('@move').its('response.statusCode').should('eq', 200)
    cy.window().its('__dinextKanbanStore.state.columnTotals').should('deep.equal', {
      Open: 0, Working: 1,
    })
    cy.reload()
    card().should('be.visible')
    cy.screenshot('kanban-writer', { capture: 'viewport' })
    cy.call('dinext_kanban.api.move_card', {
      board_name: data.board, name: data.visible, value: 'Completed',
    }, 417)
    cy.call('frappe.client.get', { doctype: 'Task', name: data.visible })
      .its('message.status').should('eq', 'Working')
  })

  it('omits other users’ cards from mixed batches and refuses direct reads', () => {
    openBoard('reader')
    cy.get(`[data-card-name="${data.hidden}"]`).should('not.exist')
    cy.call(options, { board_name: data.board, names: [data.visible, data.hidden] })
      .then(({ message }) => expect(Object.keys(message)).to.deep.equal([data.visible]))
    cy.call('frappe.client.get', { doctype: 'Task', name: data.hidden }, 403)
    cy.intercept({
      pathname: '/api/method/frappe.desk.form.load.getdoc',
      query: { doctype: 'Task', name: data.hidden },
    }).as('load')
    cy.visit('/app/task/' + data.hidden)
    cy.wait('@load').its('response.statusCode').should('eq', 403)
    cy.get('.form-layout:visible').should('not.exist')
  })

  it('does not disclose a private board even for a writable card', () => {
    cy.login(data.writer, data.password)
    cy.visit('/app')
    cy.call('frappe.desk.doctype.kanban_board.kanban_board.get_kanban_boards', { doctype: 'Task' })
      .then(({ message }) => {
        const names = message.map((board) => board.name)
        expect(names).to.include(data.board)
        expect(names).not.to.include(data.private)
      })
    cy.call('frappe.client.get', { doctype: 'Kanban Board', name: data.private }, 403)
    cy.call(options, { board_name: data.private, names: [data.visible] }, 403)
    cy.intercept('**/api/method/frappe.client.get*', (req) => {
      if (req.query.name === data.private) {
        req.alias = 'privateBoard'
      }
    })
    cy.visit(boardPath(data.private))
    cy.wait('@privateBoard').its('response.statusCode').should('eq', 403)
    cy.get('[data-card-name]').should('not.exist')
  })
})
