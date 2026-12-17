Cypress.Commands.add('login', (user, password) => {
  cy.session(user, () => {
    cy.request({
      method: 'POST',
      url: '/api/method/login',
      body: { usr: user, pwd: password },
      log: false,
    })
  }, {
    cacheAcrossSpecs: false,
    validate() {
      cy.request('/api/method/frappe.auth.get_logged_user')
        .its('body.message').should('equal', user)
    },
  })
})

Cypress.Commands.add('call', (method, args = {}, status = 200) => {
  cy.window().its('frappe.csrf_token').should('not.equal', 'None').then((token) => {
    return cy.request({
      method: 'POST',
      url: '/api/method/' + method,
      body: args,
      headers: { 'X-Frappe-CSRF-Token': token },
      failOnStatusCode: false,
      log: false,
    }).then((response) => {
      expect(response.status, method).to.equal(status)
      return response.body
    })
  })
})

export function useKanbanFixture() {
  const data = {}
  const admin = () => {
    cy.login('Administrator', Cypress.env('adminPassword'))
    cy.visit('/app')
  }
  before(() => {
    cy.task('kanbanFixture', null, { log: false }).then((local) => {
      if (local) {
        Object.assign(data, local)
      } else {
        admin()
        cy.call('dinext_kanban.tests.ui_test_helpers.seed').then(({ message }) => {
          Object.assign(data, message)
        })
      }
    })
  })
  after(() => {
    if (data.key) {
      admin()
      cy.call('dinext_kanban.tests.ui_test_helpers.cleanup', { key: data.key })
    }
  })
  return data
}
