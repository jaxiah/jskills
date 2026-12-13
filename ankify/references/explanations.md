# Writing an answer the learner can follow

These excerpts show how the same facts can support different readings. Adapt the reasoning to the card.

## Answer the question the learner is trying to settle

H4 asks "Blocking 和 non-blocking 的更新时机不同, 综合出来的电路就一定不同吗?" The front shows two isolated rising-edge blocks, one with `q = d;` and the other with `q <= d;`. It ends with "这两种写法能用同一个上升沿 D 触发器实现吗?"

The draft opens with "能. 两段代码对硬件的要求相同." That answers the last sentence. Read against the H4, it suggests the opposite conclusion. It also leaves the reader guessing when the distinction matters.

The revised answer makes both conclusions explicit.

> 两种赋值可以综合成相同的电路. 它们的区别在于后续语句什么时候能读到新值. 要判断电路会不会变, 得看这个区别有没有改变寄存器要采样的数据.
>
> 题面里两段代码都只有一句, 块内没有后续语句再读 `q`. 两种写法都要求在上升沿采样 `d`, 所以都能用同样的 D 触发器实现.
>
> 如果在同一个块里接着给 `r` 赋值, 区别就显出来了. 写 `q = d; r = q;` 时, 第二句读到刚更新的 `q`, 所以 `r` 要采到 `d`. 写 `q <= d; r <= q;` 时, 第二句读到沿前的 `q`, 所以 `r` 要采到旧 `q`.

The first paragraph gives the criterion. The two cases let the reader recover why it works. If the learner only wants to predict a particular output, keep the example focused on that prediction.

## Establish where to look before interpreting a waveform

On each rising edge a counter executes `q <= q + 1;` and `ena_reg <= (q == 8);`. The learner asks why the waveform shows the enable going high when the count reaches 9.

The draft says "看图里 `q = 8` 的那一段. 开头的沿采到的是 `7`." It switches from the visible value after the edge to the value used at the edge without telling the reader.

Give the reader a way to read the next edge independently.

> `ena_reg` 在 `q` 从 `8` 变成 `9` 的那个沿变成 `1`, 因为比较用的是沿前的 `q`.
>
> 看波形时, 先读上升沿竖线左边的 `q`, 再看右边的两个结果.
>
> - `7 → 8` 时, 用 `7` 和 `8` 比较. 沿后 `q = 8`, `ena_reg = 0`.
> - `8 → 9` 时, 用 `8` 和 `8` 比较. 沿后 `q = 9`, `ena_reg = 1`.

If the card is about BCD carry, reconnect this observation to the decision the tens digit makes.

> 个位为 `9` 的这一整拍, 进位使能已经是 `1` 了. 所以下一次个位从 `9` 回到 `0` 时, 十位能在同一个沿加一.
