# Reading feedback in context

## Recover the limit of an analogy

The learner built a gear animation to understand binary place value. They point out that meshed gears turn continuously, even while a high bit stays unchanged. Their question is "大齿轮一直在转, 为什么对应的高位却能连续几拍保持不变?"

A draft explains which half of the circle means `0` or `1`. That teaches the display convention but leaves the original concern unresolved. Make the boundary explicit and use the example to show it.

> 齿轮的转角表示计数进度. 用它来理解位权很直观, 但用它表示某一位的值就有个问题. 齿轮相互咬合, 小齿轮一动, 大齿轮也跟着动. 二进制计数器里, 低位数完一轮, 高位才翻转一次.
>
> 比如从 `000` 数到 `011`, 低两位一直在变, 代表 `q[2]` 的齿轮也一直在转. 可红线还在前半圈, `q[2]` 仍是 `0`. 到 `011 → 100` 时, 低两位从 `11` 回到 `00`, 红线正好越过半圈的分界, `q[2]` 才变成 `1`.

A neighboring card can use the same picture to ask how many ticks make half a turn. Keep that different purpose intact.

## Recover the comparison inside two quotes

Two quotes begin with "先按照 blocking 的语句顺序理清数据流". One then describes register inputs, the other describes combinational outputs. Moving both quotes verbatim can leave the learner to reconstruct the comparison.

When the learner asks to combine the ideas, state the shared rule once and show where the paths separate.

> 先按照 blocking 的语句顺序理清数据流. 在时钟触发的 procedure 里, 组合逻辑算出各寄存器的次态, 由寄存器在时钟沿一起采样. 在纯组合 procedure 里, 计算结果直接形成输出, 随输入变化而变化.

If the learner wants a familiar reminder on the front, let the question and example set it up first. If they asked only to move the original quote, preserve its words. If both quotes must remain verbatim, explain their relationship in the surrounding text where edits are allowed.
