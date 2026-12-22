import { useKanbanFixture } from '../support/commands'

describe('Kanban board counts and paging', () => {
  const data = useKanbanFixture()
  const api = 'dinext_kanban.api.'
  const grouping = '.dinext-kanban-groupby-control'
  const scroll = '.kanban-card-list:visible'
  const currentBoard = () => '/app/task/view/kanban/' + encodeURIComponent(data.paged)
  const names = ({ response }) => {
    expect(response.statusCode).to.equal(200)
    const { keys, values } = response.body.message
    return values.map(row => row[keys.indexOf('name')])
  }

  it('shows the exact total before opening a later page and keeps every card once', () => {
    cy.login(data.reader, data.password)
    cy.intercept('POST', '**/api/method/' + api + 'get_board_summary*').as('summary')
    cy.intercept('POST', '**/api/method/' + api + 'get_column_page*').as('page')
    cy.visit(currentBoard())
    cy.wait('@summary').its('response.body.message.column_totals.Open').should('equal', 36)
    let first
    cy.wait('@page').then(result => {
      first = names(result)
      expect(first).to.have.length(15)
    })
    cy.get(scroll).should('be.visible').scrollTo('bottom')
    cy.wait('@page').then(result => {
      const all = [...first, ...names(result)]
      expect(all).to.have.length(36)
      expect(new Set(all).size).to.equal(36)
      expect([...all].sort()).to.deep.equal([...data.paged_tasks].sort())
      expect(result.response.body.message.next_cursor).to.equal(null)
    })
    cy.window().its('__dinextKanbanStore.state.columnTotals.Open').should('equal', 36)
  })

  it('places grouping after the child checkbox and before the filter', () => {
    cy.login(data.writer, data.password)
    cy.visit(currentBoard())
    cy.get('.dinext-kanban-show-child-tasks-control:visible')
      .next().should('have.class', 'dinext-kanban-groupby-control')
      .next().should('have.class', 'filter-section')
    cy.get(grouping + ':visible').should('have.length', 1)
    cy.screenshot('grouping-before-filter', { capture: 'viewport' })
    cy.viewport(390, 844)
    cy.get(grouping + ':visible').should('have.length', 1).find('button').click()
    cy.get(grouping + ':visible').find('[data-value="priority"]').should('be.visible')
    cy.screenshot('grouping-mobile', { capture: 'viewport' })
  })
})
