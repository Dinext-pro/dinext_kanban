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
  before(() => {
    cy.task('kanbanFixture', null, { log: false }).then((fixture) => {
      Object.assign(data, fixture)
    })
  })
  return data
}
