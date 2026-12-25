// Dòng ghi công agent AI. Nhắc tên model trong nội dung commit (vd. adapter Gemini) vẫn hợp lệ.
const AGENT = '(claude|anthropic|codex|openai|chatgpt|copilot|cursor|gemini|devin|aider|windsurf)';
const AGENT_ATTRIBUTION = new RegExp(
  `^\\W*(co-authored-by|signed-off-by|assisted-by|generated-by)\\s*:.*\\b${AGENT}|^\\W*(generated|created|written) (with|by) \\W*${AGENT}\\b`,
  'im',
);

module.exports = {
  extends: ['@commitlint/config-conventional'],
  defaultIgnores: true,
  ignores: [
    // Older pip updates use Dependabot's default subject and signed metadata.
    (commit) => /^Update [\w.-]+ requirement (?:from [^\n]+ )?in \/apps\/api$/m.test(commit.trim().split('\n')[0]) &&
      /^updated-dependencies:$/m.test(commit) && /^Signed-off-by: dependabot\[bot\] /m.test(commit),
    (commit) => /^(Bump|Add Dependabot)\b/i.test(commit.trim()),
  ],
  plugins: [
    {
      rules: {
        'no-agent-attribution': ({ raw }) => [!AGENT_ATTRIBUTION.test(raw || ''), 'commit must not credit an AI agent (see AGENTS.md)'],
      },
    },
  ],
  rules: {
    'no-agent-attribution': [2, 'always'],
    'type-enum': [
      2,
      'always',
      ['build', 'chore', 'ci', 'docs', 'feat', 'fix', 'perf', 'refactor', 'revert', 'style', 'test', 'wip'],
    ],
    'subject-case': [2, 'never', ['start-case', 'pascal-case', 'upper-case']],
  },
};
