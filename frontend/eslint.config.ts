import { globalIgnores } from 'eslint/config'
import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'
import pluginOxlint from 'eslint-plugin-oxlint'
import pluginVueA11y from 'eslint-plugin-vuejs-accessibility'

// To allow more languages other than `ts` in `.vue` files, uncomment the following lines:
// import { configureVueProject } from '@vue/eslint-config-typescript'
// configureVueProject({ scriptLangs: ['ts', 'tsx'] })
// More info at https://github.com/vuejs/eslint-config-typescript/#advanced-setup

export default defineConfigWithVueTs(
  {
    name: 'app/files-to-lint',
    files: ['**/*.{vue,ts,mts,tsx}'],
  },

  globalIgnores(['**/dist/**', '**/dist-ssr/**', '**/coverage/**']),

  ...pluginVue.configs['flat/essential'],
  vueTsConfigs.recommended,

  // 无障碍规则。已有的问题记录在 eslint-suppressions.json 里，新代码不能再引入同类问题；
  // 修好旧问题后运行 `npx eslint . --prune-suppressions` 把记录删掉。
  ...pluginVueA11y.configs['flat/recommended'],
  {
    name: 'app/a11y-overrides',
    files: ['**/*.vue'],
    rules: {
      // label 用 for 关联控件，或者把控件包在 label 里，满足其中一种即可（WCAG 的要求）。
      // 默认配置要求两种同时满足，过于严格。
      'vuejs-accessibility/label-has-for': [
        'error',
        {
          required: { some: ['nesting', 'id'] },
          controlComponents: [
            'OrdInput',
            'OrdTextarea',
            'OrdSelect',
            'OrdSearchBox',
            'OrdFileUpload',
          ],
        },
      ],
    },
  },

  ...pluginOxlint.buildFromOxlintConfigFile('.oxlintrc.json'),
)
