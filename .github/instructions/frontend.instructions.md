---
applyTo: "frontend/**"
---

# 前端审查重点

在 `docs/review/checklist.md` 的通用规则之外，审查前端改动时特别注意：

- 组件从 `@/components/ui` 导入，不引入第三方 UI 库（见 `frontend/CLAUDE.md`）。
- 状态名称和颜色从 `src/utils/dict.ts` 读取，不在页面里新写映射表。
- 接口调用走 `src/api/` 里的统一客户端，不直接用 `fetch`；错误提示用 `getApiErrorMessage`，不要把所有失败都显示成同一句话。
- 改了 `src/api/` 的请求或返回结构时，`src/mocks/` 里对应的处理器要一起改。
- 能点击的元素用 `<button>` / `<router-link>`；表单字段有 `<label for>`；错误提示显示在字段旁边，并用 `aria-describedby` 关联。
- 颜色用 `var(--ord-color-*)`，不要写死十六进制颜色值；字号用 rem。
- 显示"成功"的提示之前，确认真的调用了后端接口并且成功了（不要留下模拟实现）。
