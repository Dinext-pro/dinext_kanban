import { useKanbanFixture } from '../support/commands'

describe('Kanban document checklists', () => {
  const fixture = useKanbanFixture()
  let board
  const card = name => cy.get(`[data-card-name="${name}"]:visible`)
  const progress = () => card(board.first).find('.kanban-checklists-progress')
  const panel = () => card(board.first).find('.kanban-checklists-panel')
  const action = label => cy.window().then(win => panel().find(`button[aria-label=${JSON.stringify(win.__(label))}]`))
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
  const closeModal = () => {
    cy.get('.modal:visible').last().should($modal => {
      const modal = $modal[0]
      expect(modal.ownerDocument.defaultView.cur_dialog?.$wrapper?.[0]).to.equal(modal)
    }).find('.btn-modal-close').click()
    cy.get('.modal:visible .btn-modal-close').should('not.exist')
  }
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

  it('shows the add-item and full-editor icons side by side and opens both dialogs', () => {
    open('writer')
    progress().click()
    const verifyRow = () => panel().find('.kanban-checklists-actions').should($row => {
      const [add, editor] = $row.find('button').get()
      expect($row.find('button')).to.have.length(2)
      expect($row.text().trim()).to.equal('')
      expect(add.querySelector('use').getAttribute('href')).to.equal('#icon-add')
      expect(editor.querySelector('use').getAttribute('href')).to.equal('#icon-list')
      for (const button of [add, editor]) {
        expect(button.getAttribute('title')).to.be.a('string').and.not.be.empty
        expect(button.getAttribute('aria-label')).to.equal(button.getAttribute('title'))
        const icon = button.querySelector('svg')
        expect(icon.getBBox().width).to.be.greaterThan(0)
        expect(icon.getBBox().height).to.be.greaterThan(0)
      }
      const addBounds = add.getBoundingClientRect()
      const editorBounds = editor.getBoundingClientRect()
      expect(addBounds.width).to.be.greaterThan(0)
      expect(editorBounds.width).to.be.greaterThan(0)
      expect(Math.abs(addBounds.top - editorBounds.top)).to.be.lessThan(1)
      expect(addBounds.right).to.be.at.most(editorBounds.left)
    })
    const verifyStatusIcons = () => progress().find('svg').should($icons => {
      const icons = $icons.toArray()
      expect(icons.map(icon => icon.querySelector('use').getAttribute('href')))
        .to.deep.equal(['#icon-clipboard', '#icon-down'])
      const win = icons[0].ownerDocument.defaultView
      const textColor = win.getComputedStyle(icons[0].parentElement).color
      for (const icon of icons) {
        expect(icon.getBBox().width).to.be.greaterThan(0)
        expect(win.getComputedStyle(icon).stroke).to.equal(textColor)
      }
    })
    const verifyItemSpacing = () => panel().find('.kanban-checklists-item').should($rows => {
      expect($rows).to.have.length(2)
      for (const row of $rows) {
        const win = row.ownerDocument.defaultView
        const panelPadding = win.getComputedStyle(row.closest('.kanban-checklists-panel')).paddingBlockStart
        expect(parseFloat(win.getComputedStyle(row).paddingBlockStart)).to.be.lessThan(parseFloat(panelPadding))
        for (const button of row.querySelectorAll('button')) {
          expect(button.getBoundingClientRect().height).to.be.at.least(32)
        }
      }
    })

    cy.window().then(win => win.frappe.ui.set_theme('light'))
    cy.get('html').should('have.attr', 'data-theme', 'light')
    verifyRow()
    verifyStatusIcons()
    verifyItemSpacing()
    cy.window().then(win => win.frappe.ui.set_theme('dark'))
    cy.get('html').should('have.attr', 'data-theme', 'dark')
    cy.viewport(390, 844)
    verifyRow()
    verifyStatusIcons()
    verifyItemSpacing()
    action('Add Checklist Item').click()
    cy.get('.modal:visible textarea[data-fieldname="subject"]').should('be.visible')
    closeModal()
    action('All Checklists').click()
    cy.get('.modal:visible .dinext-checklist-editor').should('be.visible')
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
    cy.window().then(win => {
      const addListLabel = JSON.stringify(win.__('Add Checklist'))
      const addItemLabel = JSON.stringify(win.__('Add Checklist Item'))
      card(board.first).find(`button[aria-label=${addListLabel}], button[aria-label=${addItemLabel}]`).should('not.exist')
    })
    action('All Checklists').click()
    cy.get('.modal:visible .dinext-checklist-editor').should('be.visible')
    closeModal()
  })

  it('keeps status visible in dark theme and dismisses a keyboard-opened panel', () => {
    open('writer')
    cy.window().then(win => win.frappe.ui.set_theme('dark'))
    cy.get('html').should('have.attr', 'data-theme', 'dark')
    progress().focus().type('{enter}')
    panel().should('be.visible')
    action('All Checklists').focus().type('{esc}')
    panel().should('not.exist')
    progress().should('be.focused')
  })
})
