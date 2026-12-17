module.exports = {
  video: false,
  defaultCommandTimeout: 30000,
  pageLoadTimeout: 120000,
  responseTimeout: 90000,
  includeShadowDom: true,
  viewportWidth: 1440,
  viewportHeight: 900,
  e2e: {
    specPattern: 'cypress/integration/**/*.js',
    setupNodeEvents(on) {
      // A shared local bench may use externally managed synthetic accounts.
      on('task', {
        kanbanFixture() {
          const path = process.env.KANBAN_TEST_FIXTURE
          return path ? JSON.parse(require('node:fs').readFileSync(path, 'utf8')) : null
        },
      })
    },
  },
}
