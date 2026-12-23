import { useKanbanFixture } from '../support/commands'

describe('Kanban document checklists', () => {
  const fixture = useKanbanFixture()
  let board
  const card = name => cy.get(`[data-card-name="${name}"]:visible`)
  const progress = () => card(board.first).find('.kanban-checklists-progress')
  const panel = () => card(board.first).find('.kanban-checklists-panel')
  const open = role => {
    if (fixture.sessions?.[role]) {
      cy.clearAllCookies()
      cy.setCookie('sid', fixture.sessions[role], { httpOnly: true, log: false })
    } else {
      cy.login(fixture[role], fixture.password)
    }
    cy.visit((board.route || '/app/task/view/kanban/') + encodeURIComponent(board.name) + '?_lang=en')
    cy.window().should(win => expect(win.__dinextKanbanViewInstalled, 'Kanban view loaded').to.eq(true))
    card(board.first).should('be.visible')
  }
  const closeModal = () => cy.get('.modal:visible .btn-modal-close').last().click()
  before(() => { board = fixture.checklists })

  it('shows the status and progress in both card densities', () => {
    open('writer')
    progress().should('contain.text', '1/2')
    cy.window().then(win => win.__dinextKanbanStore.commit('SET_MINIMIZE_CARDS', true))
    card(board.first).should('have.class', 'kanban-card--minimized')
    progress().should('contain.text', 'In Progress').and('contain.text', '1/2')
  })

  it('expands below the progress row and moves the next card down', () => {
    open('writer')
    let top
    card(board.second).then($card => { top = $card[0].getBoundingClientRect().top })
    progress().trigger('pointerenter', { pointerType: 'mouse' })
    panel().should('be.visible').and('contain.text', 'Sign acceptance')
    card(board.second).should($card => expect($card[0].getBoundingClientRect().top).to.be.greaterThan(top))
    panel().trigger('pointerenter', { pointerType: 'mouse' })
    panel().should('be.visible')
  })

  it('can add a named checklist from the icon on the card', () => {
    open('writer')
    card(board.second).find('button[aria-label="Add Checklist"]').click()
    cy.get('.modal:visible input[data-fieldname="title"]').type('Second card QA')
    cy.get('.modal:visible .modal-footer .btn-primary').click()
    card(board.second).find('.kanban-checklists-progress').should('contain.text', '0/0')
  })

  it('saves the checkmark immediately and shows the saved progress after reload', () => {
    open('writer')
    progress().click()
    cy.intercept('POST', '**/api/method/dinext_common.checklists.api.save*').as('saveChecklist')
    panel().find('input[aria-label="Sign acceptance"]').check()
    cy.wait('@saveChecklist').its('response.statusCode').should('eq', 200)
    progress().should('contain.text', '2/2')
    cy.reload()
    progress().should('contain.text', '2/2')
  })

  it('shows saved checklists to a reader and hides editing actions', () => {
    open('reader')
    cy.get('.modal:visible .msgprint').should('not.exist')
    progress().click()
    panel().find('input[type=checkbox]').first().should('be.disabled')
    card(board.first).find('button[aria-label="Add Checklist"]').should('not.exist')
    cy.window().then(win => panel().contains('button', win.__('All Checklists')).click())
    cy.get('.modal:visible .dinext-checklist-editor').should('be.visible')
    closeModal()
  })

  it('keeps status visible in dark theme and dismisses a keyboard-opened panel', () => {
    open('writer')
    cy.window().then(win => win.frappe.ui.set_theme('dark'))
    cy.get('html').should('have.attr', 'data-theme', 'dark')
    progress().focus().type('{enter}')
    panel().should('be.visible')
    panel().contains('button', 'All Checklists').focus().type('{esc}')
    panel().should('not.exist')
    progress().should('be.focused')
  })
})
