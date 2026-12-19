import { useKanbanFixture } from '../support/commands'

describe('Workspace navigation for Kanban boards', () => {
  const fixture = useKanbanFixture()
  const api = 'dinext_kanban.workspace_navigation.get_workspace_board'
  const sidebar = '.sidebar-item-container .item-anchor'
  const card = '.dinext-workspace-hub__card'

  function visitHub(role, theme) {
    cy.login(fixture[role], fixture.password)
    cy.visit(fixture.workspace_navigation.hub_path)
    cy.get('html').should('have.attr', 'data-theme', theme)
    cy.get('.dinext-workspace-hub__card:visible').should('exist')
  }

  function checkBoot(allowed, denied) {
    cy.window().its('frappe.boot.allowed_workspaces').should((workspaces) => {
      const names = workspaces.map(({ name }) => name)
      expect(names).to.include(allowed)
      if (denied) expect(names).not.to.include(denied)
    })
  }

  function checkBoard(board) {
    cy.location('pathname').should((path) => {
      expect(decodeURIComponent(path)).to.equal(`/app/todo/view/kanban/${board}`)
    })
    cy.get('.kanban-column:visible').should('have.length', 2)
    cy.get('[data-card-name]:visible').should('not.exist')
    cy.get('.modal:visible .msgprint').should('not.exist')
  }

  it('omits both links to the private board for a Russian reader and opens the empty public board from Desk', () => {
    const board = fixture.workspace_navigation
    visitHub('reader', 'light')
    checkBoot(board.public.workspace, board.private.workspace)
    cy.get(`${sidebar}[href="${board.public.path}"]`).should('be.visible')
    cy.get(`${sidebar}[href="${board.private.path}"]`).should('not.exist')
    cy.contains(card, 'Моя доска').should('be.visible')
    cy.contains(card, 'Private demo board').should('not.exist')

    cy.call('frappe.desk.desktop.get_workspace_sidebar_items').then(({ message }) => {
      expect(message.pages.map(({ name }) => name)).not.to.include(board.private.workspace)
    })
    cy.call(api, { workspace: board.private.workspace }).then(({ message }) => expect(message ?? null).to.equal(null))
    cy.call('frappe.client.get', { doctype: 'Kanban Board', name: board.private.board }, 403)
    cy.call('frappe.client.get_doc_permissions', { doctype: 'Kanban Board', docname: board.public.board })
      .its('message.permissions').should((permissions) => {
        expect(permissions.read).to.be.ok
        expect(permissions.write).not.to.be.ok
      })
    cy.screenshot('my-board-ru-reader', { capture: 'viewport' })
    cy.get(`${sidebar}[href="${board.public.path}"]`).click()
    checkBoard(board.public.board)
  })

  it('opens the configured private board for its owner from the English card at 390 px', () => {
    const board = fixture.workspace_navigation
    cy.viewport(390, 844)
    visitHub('writer', 'dark')
    checkBoot(board.private.workspace)
    cy.contains(card, 'My Board').should('be.visible')
    cy.contains(card, 'Private demo board').should('be.visible')
    cy.screenshot('my-board-en-mobile', { capture: 'viewport' })
    cy.contains(card, 'Private demo board').click()
    checkBoard(board.private.board)
  })
})
