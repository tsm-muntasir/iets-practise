import axe from 'axe-core'

/**
 * Runs the axe-core WCAG rule engine on rendered markup and returns readable violations.
 *
 * Two rules are off because jsdom has no layout engine: colour contrast needs real rendering, and
 * the "region" rule expects a whole page, while tests render one screen at a time. Colour contrast
 * has to be checked in a browser (see docs/TESTING.md).
 */
export async function a11yViolations(container: Element): Promise<string[]> {
  const results = await axe.run(container, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'best-practice'] },
    rules: { 'color-contrast': { enabled: false }, region: { enabled: false } },
  })
  return results.violations.map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(' ')).join('; ')})`)
}
