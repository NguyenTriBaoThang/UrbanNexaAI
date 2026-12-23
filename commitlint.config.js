module.exports = {
  extends: ['@commitlint/config-conventional'],
  defaultIgnores: true,
  ignores: [
    // Older pip updates use Dependabot's default subject and signed metadata.
    (commit) => /^Update [\w.-]+ requirement (?:from [^\n]+ )?in \/apps\/api$/m.test(commit.trim().split('\n')[0]) &&
      /^updated-dependencies:$/m.test(commit) && /^Signed-off-by: dependabot\[bot\] /m.test(commit),
    (commit) => /^(Bump|Add Dependabot)\b/i.test(commit.trim()),
  ],
  rules: {
    'type-enum': [
      2,
      'always',
      ['build', 'chore', 'ci', 'docs', 'feat', 'fix', 'perf', 'refactor', 'revert', 'style', 'test', 'wip'],
    ],
    'subject-case': [2, 'never', ['start-case', 'pascal-case', 'upper-case']],
  },
};
