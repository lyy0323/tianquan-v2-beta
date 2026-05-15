# Thinking 模型微调用于格律诗词创作：技术调研报告

> 调研日期：2026-04-20
>
> 背景：前期已验证 Qwen3-4B-Instruct 微调可产出格律基本正确、有一定审美的诗词（绝句/律诗效果最佳），但缺乏复杂 prompt 遵循能力。本报告调研如何通过微调 thinking 模型来解决这一问题。

---

## 目录

1. [核心问题分析](#1-核心问题分析)
2. [候选模型盘点](#2-候选模型盘点)
3. [关键先行工作：荀子雅韵 R1](#3-关键先行工作荀子雅韵-r1)
4. [技术路线设计](#4-技术路线设计)
5. [来自图像生成微调的启发](#5-来自图像生成微调的启发)
6. [训练数据构建方案](#6-训练数据构建方案)
7. [GRPO 奖励函数设计](#7-grpo-奖励函数设计)
8. [工具链与数据集资源](#8-工具链与数据集资源)
9. [推荐实施路径](#9-推荐实施路径)
10. [风险与开放问题](#10-风险与开放问题)
11. [参考文献](#11-参考文献)
12. [附录 A：深入问题补充调研](#附录-a四个深入问题的补充调研)
13. [附录 B：训练数据合成双链路详解](#附录-b训练数据合成--正推与反推双链路详解)

---

## 1. 核心问题分析

### 1.1 当前瓶颈

前期 Qwen3-4B-Instruct 微调的结果表明：

- **格律能力**：在给定关键词的情况下，模型已能产出平仄基本正确的绝句和律诗
- **审美水平**：有一定的意象选择和遣词能力
- **核心短板**：复杂 prompt 遵循能力不足 —— 当用户要求特定题材、意境、用典、风格、韵部组合时，模型无法可靠地同时满足多个约束

### 1.2 为什么 Thinking 模型能解决这个问题

Thinking（推理）模型在生成最终输出之前，会先产出一段 chain-of-thought（思维链），在 `<think>...</think>` 标签内完成：

1. **需求拆解**：将用户复杂 prompt 分解为子约束（题材、韵部、平仄格式、风格、意象要求等）
2. **规划先行**：先规划整首诗的韵脚、平仄格式、意象布局，再逐句生成
3. **自我校验**：在思维链中检查已生成的内容是否满足约束，发现问题可自我纠正
4. **约束调和**：当多个约束冲突时（如某个字既要满足平仄又要符合意境），能在思维链中权衡取舍

Anthropic 的可解释性研究 [1] 发现，模型在写诗时会**提前规划押韵词**，先想好韵脚再反推整句。这为 thinking 模型在诗词创作中的优势提供了实证支持。

---

## 2. 候选模型盘点

### 2.1 可蒸馏的大型 Reasoning 教师模型

| 模型 | 参数规模 | 激活参数 | 架构 | 许可证 | 蒸馏政策 |
|------|---------|---------|------|--------|---------|
| **DeepSeek V3.2** | 671B | 37B (MoE) | MoE + MLA + DSA | MIT | 明确允许蒸馏训练其他 LLM [2] |
| **DeepSeek V3.2-Speciale** | 671B | 37B | 同上（高算力推理版） | MIT | 同上 |
| **GLM-5** | 744B | 40B (MoE) | MoE 256专家×8激活 | MIT | MIT 许可，允许蒸馏、修改、商用 [3] |
| **GLM-5.1** | 744B | 40B | 同上（后训练升级） | MIT | 同上 [4] |

**关键发现**：

- **DeepSeek V3.2** 已有一套成熟的"专家蒸馏"方法论 [5]：针对数学、编程、推理等六个领域训练专家模型，用专家生成高质量训练数据反哺通用模型。此方法可迁移到诗词领域。
- **GLM-5** 的核心创新是"跨阶段在线蒸馏"（Cross-stage Online Distillation）[6]：将 SFT → Reasoning RL → Agentic RL → General RL 各阶段的 checkpoint 作为教师模型进行蒸馏，有效克服灾难性遗忘。
- **两者均无官方 4-8B 小模型变体**。需要自行蒸馏到小模型底座上。

### 2.2 可用的 4-8B 小模型底座

| 模型 | 参数 | 是否具备 Thinking | 中文能力 | 许可证 | 推荐度 |
|------|-----|-----------------|---------|--------|-------|
| **Qwen3-4B-Thinking-2507** | 4B | 原生支持 | 极强（阿里专项优化） | Apache 2.0 | **首选** |
| **Qwen3-8B** | 8B | Thinking/Non-thinking 双模式 | 极强 | Apache 2.0 | 高 |
| **DeepSeek-R1-Distill-Qwen-7B** | 7B | 已从 R1 蒸馏获得推理能力 | 强（Qwen2.5 底座） | Apache 2.0 | 高 |
| **DeepSeek-R1-Distill-Llama-8B** | 8B | 已从 R1 蒸馏获得推理能力 | 中等（Llama 底座） | Llama 3.1 | 中 |
| **Qwen3-4B-Instruct** | 4B | 不支持 | 极强 | Apache 2.0 | 已验证基线 |

**推荐分析**：

1. **Qwen3-4B-Thinking-2507** [7]：最小的原生 thinking 模型，中文能力出众。2507 版本已将 Thinking 和 Instruct 拆分为独立模型（基于社区反馈，认为一个模型切换两种模式效果不理想）。4B 参数在消费级 GPU 上可训练（QLoRA 约需 16GB VRAM）。但 4B 模型的参数容量有限，可能限制诗词的词汇丰富度和意境深度。

2. **Qwen3-8B** [8]：参数翻倍，创作空间更大。Qwen3 技术报告显示 Qwen3-4B 可达 Qwen2.5-72B-Instruct 的推理水平，8B 则更强。训练需要更多资源（全量训练约 60GB VRAM，QLoRA 可降至 ~24GB）。

3. **DeepSeek-R1-Distill-Qwen-7B** [9]：已经过 800K 推理样本的蒸馏微调，具备成熟的 `<think>` 推理模式。但蒸馏训练数据偏向数学/编程/逻辑推理，古典诗词方面可能需要额外适配。底座为 Qwen2.5-Math-7B，中文能力略弱于 Qwen3 系列。

### 2.3 推荐选择

**主线方案：Qwen3-8B（thinking mode）+ DeepSeek V3.2 / GLM-5 蒸馏数据**

理由：
- 8B 参数提供了格律约束与审美创作之间的较好平衡
- 原生 thinking 架构，无需从零训练推理能力
- Qwen3 系列中文预训练数据质量极高
- 已有前期 Qwen3-4B-Instruct 的经验可迁移

**备选方案：Qwen3-4B-Thinking-2507**（如果算力受限）

---

## 3. 关键先行工作：荀子雅韵 R1

### 3.1 概述

**Xunzi-Yayun-R1**（荀子雅韵 R1）[10] 是 2025 年发表于 *npj Heritage Science*（Nature 子刊）的研究，**直接验证了 GRPO + 规则奖励 + 蒸馏 在唐诗生成上的可行性**，是我们方案最重要的参考。

### 3.2 技术路径

```
DeepSeek-R1-671B（教师模型）
    │
    ├─ 数据蒸馏：生成带推理链的诗词训练数据
    │
    ▼
SFT 阶段：在 32B 模型上微调
    │
    ├─ 构建连续规则编码机制
    │   将离散格律规则转化为可微分奖励信号
    │
    ▼
GRPO 强化学习：双优化目标
    │
    ├─ 格式奖励（Format Reward）
    │   └─ 字数、行数、结构
    │
    ├─ 内容奖励（Content Reward）
    │   ├─ 平仄准确率（权重 40%）
    │   ├─ 押韵正确性（权重 30%）
    │   ├─ 对仗工整度（权重 20%）
    │   └─ 字数规范度（权重 10%）
    │
    ▼
RAG 增强：检索平水韵库
    └─ 实时获取韵部信息辅助生成
```

### 3.3 核心结果

- **86.34 分**（带 RAG），超越 DeepSeek 在唐诗生成上的表现
- **仅用 1K 训练数据**即在格律准确性上超越 DeepSeek-32B
- 首次在 32B 模型上实现了可与大模型比肩的格律诗生成能力

### 3.4 对我们的启示

1. **数据效率极高**：GRPO + 规则奖励的组合使得少量数据即可有效训练
2. **规则奖励设计可直接复用**：平仄/押韵/对仗/字数的加权评分体系
3. **关键差距**：荀子雅韵用的是 32B 模型；我们目标是 4-8B，需要更精巧的蒸馏策略
4. **RAG 组件值得保留**：平水韵检索显著提升了韵部准确性

---

## 4. 技术路线设计

### 4.1 整体流程

```
Phase 0: 数据合成
┌────────────────────────────────────────────────┐
│  DeepSeek V3.2 / GLM-5（教师模型）              │
│    ├─ 生成带 <think> 思维链的诗词创作数据        │
│    ├─ 思维链中包含：需求分析→韵部选择→           │
│    │  平仄规划→意象布局→逐句创作→自检修改        │
│    └─ 覆盖各类复杂 prompt（题材/风格/典故/约束）  │
└────────────────────────────────────────────────┘
                    │
                    ▼
Phase 1: 冷启动 SFT
┌────────────────────────────────────────────────┐
│  Qwen3-8B + LoRA/QLoRA                          │
│    ├─ 在教师蒸馏数据上 SFT                      │
│    ├─ 学习 thinking 模式下的诗词创作流程         │
│    └─ 获得基础的格律意识和 prompt 遵循能力       │
└────────────────────────────────────────────────┘
                    │
                    ▼
Phase 2: GRPO 强化学习
┌────────────────────────────────────────────────┐
│  基于规则的可验证奖励（RLVR）                    │
│    ├─ 格律奖励：平仄、押韵、对仗、字数           │
│    ├─ prompt 遵循奖励：是否满足用户各项要求       │
│    ├─ 格式奖励：<think> 标签格式正确性           │
│    └─ GRPO 无需价值网络，内存效率高               │
└────────────────────────────────────────────────┘
                    │
                    ▼
Phase 3: 审美对齐（可选）
┌────────────────────────────────────────────────┐
│  DPO 偏好优化                                    │
│    ├─ 构建偏好对：高审美 vs 低审美的诗词          │
│    ├─ 对比维度：意象、遣词、意境、用典             │
│    └─ 直接偏好优化，无需单独的奖励模型             │
└────────────────────────────────────────────────┘
                    │
                    ▼
Phase 4: Agentic RL（进阶，见附录 A.4）
┌────────────────────────────────────────────────┐
│  工具增强的 Agentic 强化学习                      │
│    ├─ 模型在 <think> 中调用方寸 API               │
│    │   ├─ /api/rhyme/lookup → 韵部查询            │
│    │   ├─ /api/dictionary/search → 对仗/词汇      │
│    │   ├─ /api/dictionary/allusion → 典故检索      │
│    │   └─ /api/validate_meter → 格律自检           │
│    ├─ Token masking: 工具返回不计算梯度            │
│    ├─ 渐进式 horizon: 单工具→多工具→完整循环       │
│    └─ 最终形态：自主查韵、查典、自检修改的诗人Agent │
└────────────────────────────────────────────────┘
```

### 4.2 为什么分三阶段

这一设计借鉴了 Qwen3 的四阶段后训练流程 [11]（长思维链冷启动 → 推理 RL → 思维模式融合 → 通用 RL）和 GLM-5 的跨阶段在线蒸馏 [6]，核心逻辑是：

1. **SFT 先建立基线**：让模型"知道"什么是好的格律诗、thinking 过程应该包含什么
2. **GRPO 强化硬约束**：格律规则是可验证的（correct/incorrect），天然适合 RLVR
3. **DPO 提升软指标**：审美是主观的，适合偏好学习

研究 [12] 证实了 "SFT → RL 序列训练" 收敛更快、更稳定，优于同时优化所有目标。

### 4.3 关于 Thinking 能力的保持

微调 thinking 模型时需特别注意推理能力退化（"thinking collapse"）问题 [13]：

- **训练数据必须包含 `<think>` 标签**：否则模型可能丢失推理能力
- **LLaMA-Factory 中的模板选择**：使用 `qwen3` 模板而非 `default`，否则可能出现空 `<think>` 标签或无法控制 thinking 行为 [14]
- **LoRA 合并后行为变化**：合并 LoRA 适配器后可能改变 thinking 行为，需在推理时显式设置 `enable_thinking=True/False`
- **2507 版本的独立模型**：Qwen 官方已将 Thinking 和 Instruct 拆分，建议直接使用 Thinking 版本作为底座

---

## 5. 来自图像生成微调的启发

诗词创作与图像生成有深层相似性：都是**有约束的艺术创作** —— 需要同时满足形式约束（格律/构图）和审美目标（意境/视觉美感）。以下是可迁移的核心技术思路。

### 5.1 自适应 LoRA 秩（Adaptive LoRA Rank）

**图像生成中的发现**：不同层、不同任务需要不同的 LoRA 秩 [15]。低秩适合保持灵活性，高秩适合学习精确约束，固定秩会严重限制效果。

**诗词迁移**：
- **高秩层**：处理平仄格式、韵部约束等硬规则的层，需要更大的参数空间精确编码规则
- **低秩层**：处理意象选择、遣词造句等创造性部分的层，保持词汇和意象的多样性
- 可参考自适应 LoRA 框架 [15]，对不同 transformer 层设置不同秩

### 5.2 ControlNet 式的约束注入

**图像生成中的方法**：ControlNet [16] 通过独立的"零卷积"分支注入空间约束（边缘图、深度图、姿态等），不损害基础模型的生成能力。ControlAR [17] 进一步支持可调控制强度。

**诗词迁移思路**（概念性对应，非架构复制）：
- **格律"控制信号"**：将目标格律格式（如"仄仄平平仄，平平仄仄平"）作为额外输入条件
- **可调强度**：在严格遵守格律和自由创作之间提供滑动条，类似 ControlAR 的控制强度调节
- **实现方式**：可在 prompt 中以结构化格式提供格律模板，或在训练数据的 `<think>` 部分显式规划格律

### 5.3 渐进式课程学习（Curriculum Learning）

**图像生成中的实践**：ObjBlur [18] 从强模糊逐步过渡到清晰图像，稳定训练过程。课程一致性模型 [19]（CVPR 2025）通过知识差异度量动态调整教师难度。

**诗词训练课程设计**：

```
阶段 1（基础结构）
  └─ 训练目标：字数正确、行数正确、基本句式
  └─ 数据：简单绝句，格律要求宽松

阶段 2（格律约束）
  └─ 训练目标：平仄准确、押韵正确
  └─ 数据：标准格律绝句和律诗

阶段 3（对仗与复杂格式）
  └─ 训练目标：律诗颔联颈联对仗、词牌格式
  └─ 数据：对仗严谨的律诗，常见词牌

阶段 4（审美与创作）
  └─ 训练目标：意象选择、意境营造、用典
  └─ 数据：名家名篇 + 带审美点评的训练样本

阶段 5（复杂 prompt 遵循）
  └─ 训练目标：同时满足多项用户约束
  └─ 数据：复杂指令 + 对应高质量创作
```

### 5.4 对比学习与负样本策略

**图像生成中的方法**：NSYNC [20] 通过生成"通用风格"负样本与目标风格正样本做对比训练，有效捕捉细粒度风格差异。

**诗词迁移**：
- **正样本**：格律严谨、意境优美的经典诗词
- **硬负样本**：
  - 平仄错误但语义通顺的诗
  - 格律正确但意象陈腐的诗（"月""花""愁"堆砌）
  - 形式正确但句意不通的诗
- **训练方式**：在 DPO 阶段使用对比对，教模型区分"合格"和"优秀"

### 5.5 多目标优化与帕累托前沿

**图像生成中的思路**：同时优化 prompt 忠实度与视觉美感，生成帕累托最优解集 [21]。

**诗词中的多目标**：
- 目标 1：格律准确性（硬约束）
- 目标 2：审美质量（软约束）
- 目标 3：prompt 遵循度（用户需求）

实践中通过**加权奖励函数**近似处理，但需注意各目标间的张力：过度强调格律可能牺牲自然流畅，过度追求美感可能放松格律。

### 5.6 双奖励模型架构

**图像生成中的实践**：ImageReward [22] 和 PickScore 分别评估"text-image alignment"和"aesthetic quality"，DALL-E 3 等系统使用多维度评分。

**诗词对应设计**：
- **结构奖励模型**：评估格律、韵部、字数、对仗（类比 text-image alignment）
- **审美奖励模型**：评估意境、遣词、意象、情感（类比 aesthetic quality）
- 两个奖励信号可在 GRPO 中加权组合

---

## 6. 训练数据构建方案

### 6.1 教师模型蒸馏数据的 Thinking 格式

核心：训练数据中的 `<think>` 部分应模拟**人类诗人的创作思维过程**。

```xml
<|user|>
请以"春雨江南"为题，写一首七言律诗。要求：
1. 使用平水韵"七阳"韵部
2. 意境清新淡远
3. 颔联颈联需严格对仗
4. 融入"烟柳"意象

<|assistant|>
<think>
## 需求分析
用户要求写一首七言律诗，主题是"春雨江南"。具体约束：
- 体裁：七言律诗（八句，每句七字）
- 韵部：平水韵"七阳"（韵字可选：阳、芳、香、长、光、霜、凉、裳、堂、忙……）
- 意境：清新淡远
- 对仗：颔联（3-4句）、颈联（5-6句）必须对仗
- 特殊要求：融入"烟柳"意象

## 格律规划
七言律诗首句入韵式（仄起平收）的平仄格式：
  首联：仄仄平平仄仄平（韵），平平仄仄仄平平（韵）
  颔联：平平仄仄平平仄，仄仄平平仄仄平（韵）
  颈联：仄仄平平平仄仄，平平仄仄仄平平（韵）
  尾联：平平仄仄平平仄，仄仄平平仄仄平（韵）

## 韵脚选择
从"七阳"韵部选韵脚字：
- 第1句（入韵）：芳
- 第2句：长
- 第4句：香
- 第6句：凉
- 第8句：阳

## 意象规划
春雨江南的意象库：烟柳（必选）、画桥、小舟、杏花、燕子、青瓦、白墙、
水巷、蓑衣、斜风细雨、远山含黛

## 逐联构思

首联：点明春雨江南的大场景
  "细雨如丝润物芳" — 仄仄平平仄仄平 ✓ 韵"芳" ✓
  "江南三月水云长" — 平平仄仄仄平平 ✓ 韵"长" ✓

颔联：需对仗，展开具体景物
  "烟柳画桥迷远浦" — 平仄仄平平仄仄 ✓
  "杏花深巷送微香" — 仄平平仄仄平平 ✓ 韵"香" ✓
  对仗检查：烟柳/杏花（植物对植物 ✓），画桥/深巷（景物对景物 ✓），
            迷/送（动词对动词 ✓），远浦/微香（偏正对偏正 ✓）

[...继续颈联、尾联的构思与自检...]
</think>

细雨如丝润物芳，江南三月水云长。
烟柳画桥迷远浦，杏花深巷送微香。
[...]
```

### 6.2 训练数据的类型分布

建议构建以下比例的数据集（总量 5K-20K 条）：

| 类型 | 比例 | 说明 |
|------|------|------|
| 简单绝句（五言/七言） | 30% | 基础格律训练 |
| 标准律诗（五言/七言） | 25% | 含对仗要求 |
| 复杂约束的绝句/律诗 | 20% | 多约束 prompt 遵循 |
| 词（常见词牌） | 10% | 扩展体裁能力 |
| 格律讲解/分析 | 10% | 强化格律知识 |
| 负样本（含错误的自检修正） | 5% | 教模型识别和纠正格律错误 |

### 6.3 数据合成的具体方法

**步骤 1：Prompt 设计**

为教师模型（DeepSeek V3.2 / GLM-5）设计 system prompt，要求其以诗人身份、在 `<think>` 中展示完整创作过程：

```
你是一位精通格律的古典诗词大师。用户给出创作要求后，你需要在 <think> 标签中
展示完整的创作过程，包括：
1. 需求分析：拆解用户的各项要求
2. 体裁确认：明确格式（绝句/律诗/词等）及平仄格式
3. 韵部选择：从平水韵中选择韵部和韵脚字
4. 意象规划：列出可用的意象和典故
5. 逐句创作：逐句写出，标注平仄并自检
6. 整体检查：确认所有约束都已满足
然后在 <think> 标签外给出最终的诗词作品。
```

**步骤 2：Prompt 多样化**

构建覆盖各种复杂度的用户指令：
- 简单："写一首咏梅的五言绝句"
- 中等："以'秋夜登楼'为题，写一首七言律诗，用平水韵'一东'韵"
- 复杂："写一首七言律诗，主题为送友人赴边塞。要求：1) 用'十四寒'韵部 2) 首联点明送别场景 3) 颔联用对比手法写塞外风光 4) 颈联化用王昌龄'但使龙城飞将在'的意境 5) 尾联以积极豪放的格调收束"

**步骤 3：质量过滤**

教师模型生成后，使用自动化工具过滤：
- 平仄检测（pypinyin + 平水韵库）
- 韵脚验证
- 字数/行数格式检查
- `<think>` 标签完整性
- 约束覆盖度（prompt 中的要求是否都被满足）

仅保留通过所有检查的样本，或保留接近通过但有少量可修正错误的样本（用于负样本训练）。

---

## 7. GRPO 奖励函数设计

### 7.1 GRPO 基本原理

GRPO（Group Relative Policy Optimization）[23] 是 DeepSeek-R1 的核心 RL 算法：

- 对每个输入生成 N 个候选响应（如 N=16 或 64）
- 对每个响应用奖励函数评分
- 通过组内比较估计优势值（无需独立的价值网络）
- 使用 KL 散度惩罚防止偏离参考策略太远

**优势**：相比 PPO 节省约 50% 内存（无需价值网络），训练更稳定。

### 7.2 诗词创作的奖励函数设计

参考荀子雅韵 R1 [10] 的奖励体系，为格律诗词设计如下多维奖励函数：

```python
def poetry_reward(prompt, response):
    """
    综合奖励函数
    """
    # 1. 格式奖励（权重 0.15）
    format_score = check_format(response)
    #   - <think> 标签是否完整
    #   - 字数是否正确（五言/七言）
    #   - 行数是否正确
    #   - 标点符号是否规范

    # 2. 平仄奖励（权重 0.30）
    tonal_score = check_tonal_pattern(response)
    #   - 逐字检查平仄是否符合格律要求
    #   - 处理多音字时取诗词中常用读音
    #   - "一三五不论，二四六分明" 的灵活处理
    #   - 使用 pypinyin 库 + 平水韵数据库

    # 3. 押韵奖励（权重 0.25）
    rhyme_score = check_rhyme(response)
    #   - 韵脚是否属于同一韵部（平水韵）
    #   - 是否一韵到底
    #   - 首句是否按要求入韵或不入韵

    # 4. 对仗奖励（权重 0.15，仅律诗生效）
    parallelism_score = check_parallelism(response)
    #   - 颔联、颈联的词性对仗
    #   - 结构对称性
    #   - 平仄相对

    # 5. prompt 遵循奖励（权重 0.15）
    compliance_score = check_prompt_compliance(prompt, response)
    #   - 是否满足用户指定的题材
    #   - 是否使用了要求的韵部
    #   - 是否融入了指定的意象/典故
    #   - 可用 LLM-as-judge 评估

    # 加权组合
    total = (0.15 * format_score +
             0.30 * tonal_score +
             0.25 * rhyme_score +
             0.15 * parallelism_score +
             0.15 * compliance_score)

    return total
```

### 7.3 奖励函数的实现要点

**平仄检测**：
- **推荐方案**：直接调用方寸 API `/api/validate_meter`，内置中古音系统，正确处理入声字，覆盖 2500+ 词牌变体（详见附录 A.2）
- 备用方案：使用 [pypinyin](https://github.com/mozillazg/python-pinyin) + 平水韵映射表（入声字需特殊处理，现代普通话无入声）
- 参考工具：[Couyun 格律校验工具](https://github.com/hulbji/couyun)、[52诗词格律检测工具](https://www.52shici.com/zd/shi.php)

**押韵检测**：
- **推荐方案**：方寸 API `/api/validate_meter` 返回值中直接包含 `rhyme_name`、`rhyme_chars`、`rhyme_groups` 等完整韵部信息
- 备用方案：使用 `/api/rhyme/lookup` 查询韵部字表做离线匹配
- 支持三种韵书：平水韵、词林正韵、中华通韵

**对仗检测**：
- 方寸 API `/api/dictionary/search?mode=pair` 提供基于语料统计的历史对仗数据
- 结合中文词性标注（jieba / LAC / HanLP）检查结构对称性
- 参考 [对仗检测研究](https://openhumanitiesdata.metajnl.com/articles/10.5334/johd.488)

---

## 8. 工具链与数据集资源

### 8.1 诗词数据集

| 资源 | 内容 | 链接 |
|------|------|------|
| chinese-poetry | 全唐诗 ~55,000 首 + 全宋诗 ~260,000 首 + 全宋词 ~21,050 首 | [GitHub](https://github.com/chinese-poetry/chinese-poetry) |
| ORCHESTRA | 搜韵网诗词数据，含丰富标注 | [GitHub](https://github.com/nk2028/ORCHESTRA-dataset) |
| llm-dataset-chinese-poetry | 专为 LLM 微调优化的诗词数据集 | [GitHub](https://github.com/CanvaChen/llm-dataset-chinese-poetry) |
| THUAIPoet Datasets | 清华 NLP 组的诗词研究数据集 | [GitHub](https://github.com/THUNLP-AIPoet/Datasets) |
| 古诗词分类数据集 | 2,918 首诗，7 个主题分类 | [Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/6QJ7RK) |

### 8.2 格律检测工具

| 工具 | 用途 | 链接 |
|------|------|------|
| pypinyin | Python 拼音/声调获取 | [GitHub](https://github.com/mozillazg/python-pinyin) |
| Couyun (诗词格律校验) | 诗词格律自动检测 | [GitHub](https://github.com/hulbji/couyun) |
| 52诗词在线检测 | 在线格律验证工具 | [网站](https://www.52shici.com/zd/shi.php) |
| COPE (Classical Poetry IDE) | 古典诗词创作 IDE | [GitHub](https://github.com/LingDong-/cope) |
| 搜韵网 | 综合诗词数据库 + 格律查询 | [网站](https://www.souyun.com/) |

### 8.3 训练框架

| 框架 | 特点 | 支持模型 | 链接 |
|------|------|---------|------|
| MS-SWIFT | 支持 SFT/DPO/GRPO，覆盖 600+ LLM | Qwen3, GLM-5, DeepSeek 等 | [GitHub](https://github.com/modelscope/ms-swift) |
| LLaMA-Factory | 一站式 LLM 微调平台 | Qwen3, DeepSeek 等 | [GitHub](https://github.com/hiyouga/LLaMA-Factory) |
| Unsloth | 2x 加速 LoRA/QLoRA 训练 | Qwen3, DeepSeek 等 | [网站](https://unsloth.ai/) |
| TRL (Hugging Face) | 官方 RLHF/DPO/GRPO 库 | 通用 | [GitHub](https://github.com/huggingface/trl) |
| Open-R1 | DeepSeek-R1 开源复现 | DeepSeek-R1 系列 | [GitHub](https://github.com/huggingface/open-r1) |

---

## 9. 推荐实施路径

### 9.1 第一阶段：数据合成（预计 1-2 周）

1. **搭建教师推理管线**：部署 DeepSeek V3.2 API 或 GLM-5 API 用于批量推理
2. **设计 prompt 模板库**：覆盖 100+ 种不同复杂度的诗词创作指令
3. **批量合成数据**：生成 10K-20K 条带 `<think>` 思维链的训练样本
4. **自动化质量过滤**：使用格律检测工具筛选，预期保留率 40-60%
5. **人工抽检**：随机抽取 5-10% 进行人工审查

### 9.2 第二阶段：SFT 微调（预计 1 周）

1. **底座选择**：Qwen3-8B（或 Qwen3-4B-Thinking-2507 如果算力受限）
2. **训练配置**：
   - 方法：QLoRA（4-bit 量化 + LoRA r=64, alpha=128）
   - 训练轮次：2-3 epochs
   - 学习率：1e-4 ~ 2e-4
   - 模板：qwen3（确保 `<think>` 标签正确处理）
   - 工具：LLaMA-Factory 或 MS-SWIFT
3. **验证**：在保留的测试集上评估格律准确率和 prompt 遵循率

### 9.3 第三阶段：GRPO 强化学习（预计 1-2 周）

1. **实现奖励函数**：编码平仄/押韵/对仗/prompt 遵循的奖励计算
2. **GRPO 训练配置**：
   - 每个 prompt 采样 8-16 个响应
   - 使用 vLLM 加速采样
   - 温度 0.6-0.7（DeepSeek 推荐的推理模型温度范围 [9]）
   - 工具：MS-SWIFT `swift rlhf --rlhf_type grpo`
3. **持续评估**：监控奖励曲线和格律准确率

### 9.4 第四阶段：DPO 审美对齐（可选，预计 1 周）

1. **构建偏好数据集**：
   - 用 Phase 2 模型生成多个候选
   - 请教师模型或人工评估审美质量
   - 构建 (prompt, chosen, rejected) 三元组
2. **DPO 训练**：在 SFT+GRPO 的 checkpoint 上进行

### 9.5 评估体系

| 维度 | 自动化指标 | 目标 |
|------|-----------|------|
| 格式正确性 | 字数/行数准确率 | >98% |
| 平仄准确率 | 逐字平仄检测 | >85%（荀子雅韵标准） |
| 押韵正确性 | 韵部一致性检测 | >90% |
| 对仗工整度 | 词性/结构对称性 | >75% |
| prompt 遵循率 | LLM-as-Judge 评估 | >80% |
| 综合审美 | 人工评分（5分制） | >3.5 |

---

## 10. 风险与开放问题

### 10.1 已知风险

1. **4-8B 模型容量限制**：荀子雅韵在 32B 上验证成功，缩小到 4-8B 后格律准确率和创作质量可能有显著下降。缓解策略：更精细的数据筛选 + RAG 辅助。

2. **Thinking 能力退化**：微调过程中可能破坏原有的推理能力 [13]。缓解策略：保持 `<think>` 标签格式、使用正确的模板、控制学习率。

3. **平仄系统的复杂性**：中古音与现代普通话的声调差异（尤其入声字）使自动化检测有固有误差。缓解策略：使用平水韵数据库而非仅依赖 pypinyin。

4. **审美评估的主观性**：诗词审美难以完全自动化评估。缓解策略：DPO + 人工评估相结合。

5. **教师模型蒸馏数据的质量天花板**：如果 DeepSeek V3.2 / GLM-5 本身的古诗水平有限，蒸馏数据质量也会受限。有评论指出 GLM-5 的训练数据可能来自 Claude [6]。缓解策略：多教师交叉验证、人工审核关键样本。

### 10.2 开放问题

1. **最优模型大小**：4B vs 8B 在格律诗创作中的 trade-off 需要实验验证
2. **RAG 集成方式**：是在推理时检索平水韵信息，还是在训练数据中内化这些知识？
3. **词（Ci）的支持**：词牌格律远比绝句/律诗复杂（各词牌格式不同），是否需要单独处理？
4. **古今语言差异**：是否需要在预训练阶段进行古文 CPT（Continue Pre-Training）？
5. **G2RPO-A**（Guided GRPO with Adaptive guidance）[24]：专为小模型设计的改进 GRPO，能自动调整引导强度，值得评估是否优于标准 GRPO

---

## 11. 参考文献

### 模型与架构

[1] Anthropic. "Tracing the thoughts of a large language model." 2025. https://www.anthropic.com/research/tracing-thoughts-language-model

[2] DeepSeek-AI. "DeepSeek-R1." GitHub. https://github.com/deepseek-ai/DeepSeek-R1

[3] Zhipu AI. "GLM-5." https://glm5.net/

[4] MindStudio. "What Is GLM 5.1? The MIT-Licensed Open-Source Model." https://www.mindstudio.ai/blog/what-is-glm-5-1-open-source-coding-model-3

[5] BentoML. "The Complete Guide to DeepSeek Models: V3, R1, V3.1, V3.2 and Beyond." https://www.bentoml.com/blog/the-complete-guide-to-deepseek-models-from-v3-to-r1-and-beyond

[6] 智源社区. "重磅！智谱把GLM-5的所有技术细节都公开了." https://hub.baai.ac.cn/view/52685 ; 博客园. "GLM-5技术细节剖析." https://www.cnblogs.com/Yanjy-OnlyOne/p/19633185

[7] Qwen Team. "Qwen3-4B-Thinking-2507." Hugging Face. https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507

[8] Qwen Team. "Qwen3: Think Deeper, Act Faster." https://qwenlm.github.io/blog/qwen3/ ; 技术报告: https://arxiv.org/abs/2505.09388

[9] DeepSeek-AI. "DeepSeek-R1-Distill-Qwen-7B." Hugging Face. https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B

### 诗词生成研究

[10] Xunzi-Yayun-R1. "Large language models learning to write rhyming Tang poetry: A Xunzi Yayun R1 case study." *npj Heritage Science* (Nature). https://www.nature.com/articles/s40494-025-02087-x ; GitHub: https://github.com/Xunzi-LLM-of-Chinese-classics/XunziALLM

[11] Qwen Team. "Qwen3 Technical Report." *arXiv:2505.09388*. https://arxiv.org/abs/2505.09388

[12] OpenAI Cookbook. "Fine-Tuning Techniques: SFT, DPO, and RFT." https://cookbook.openai.com/examples/fine_tuning_direct_preference_optimization_guide

[13] "On the Impact of Fine-Tuning on Chain-of-Thought Reasoning." *NAACL 2025*. https://aclanthology.org/2025.naacl-long.584.pdf ; arXiv: https://arxiv.org/abs/2411.15382

[14] LLaMA-Factory Issues. "Qwen3-4B lora微调合并后仍输出thinking过程." https://github.com/hiyouga/LLaMA-Factory/issues/7978 ; "Qwen3-VL微调出现think标签." https://github.com/hiyouga/LlamaFactory/issues/9392

### 图像生成微调技术

[15] "Not All Layers Are Created Equal: Adaptive LoRA Ranks for Personalized Image Generation." *arXiv*. https://arxiv.org/html/2603.21884v1

[16] ControlNet. GitHub. https://github.com/lllyasviel/ControlNet

[17] ControlAR. "Controllable Image Generation." *ICLR 2025*. https://proceedings.iclr.cc/paper_files/paper/2025/file/185087ea328b4f03ea8fd0c8aa96f747-Paper-Conference.pdf

[18] "ObjBlur: A Curriculum Learning Approach With Progressive Object-Level Blurring." *arXiv*. https://arxiv.org/abs/2404.07564

[19] "See Further When Clear: Curriculum Consistency Model." *CVPR 2025*. https://openaccess.thecvf.com/content/CVPR2025/papers/Liu_See_Further_When_Clear_Curriculum_Consistency_Model_CVPR_2025_papers.pdf

[20] NSYNC. "Negative Synthetic Image Generation for Contrastive Training." *arXiv*. https://arxiv.org/html/2511.01517

[21] "Multi-Objective Optimization in Machine Learning." *JISEM*. https://www.jisem-journal.com/download/35_JISEM%2010.pdf

[22] "ImageReward: Learning and Evaluating Human Preferences for Text-to-Image Generation." *arXiv*. https://arxiv.org/html/2304.05977v4

### GRPO 与强化学习

[23] DeepSeek-AI. "DeepSeek-R1: Incentivizing Reasoning Capability in LLMs via Reinforcement Learning." *arXiv:2501.12948*. https://arxiv.org/abs/2501.12948

[24] G2RPO-A. "Guided Group Relative Policy Optimization with Adaptive Guidance." *arXiv*. https://arxiv.org/html/2508.13023v1

[25] Cameron R. Wolfe. "Group Relative Policy Optimization (GRPO)." https://cameronrwolfe.substack.com/p/grpo

[26] GRPO Illustrated. https://epichka.com/blog/2025/grpo/

### 蒸馏与训练方法

[27] 知乎. "DeepSeek V3到V3.2的演进之路." https://zhuanlan.zhihu.com/p/1979850930204727111

[28] 知乎. "2026大模型架构概览：GLM 5 & DSV3.2." https://zhuanlan.zhihu.com/p/2015756101291894133

[29] Hugging Face. "Fine-tune Deepseek-R1 with a Synthetic Reasoning Dataset." https://huggingface.co/blog/sdiazlor/fine-tune-deepseek-with-a-synthetic-reasoning-data

[30] 阿里云. "蒸馏DeepSeek-R1等深度推理大模型." https://help.aliyun.com/zh/pai/use-cases/distillation-solution-of-llm-for-deep-reasoning

[31] "Thinking Slow, Fast: Scaling Inference Compute with Distilled Reasoners." *arXiv:2502.20339*. https://arxiv.org/abs/2502.20339

### 诗词工具与数据集

[32] chinese-poetry. "最全中华古诗词数据库." GitHub. https://github.com/chinese-poetry/chinese-poetry

[33] ORCHESTRA Dataset. GitHub. https://github.com/nk2028/ORCHESTRA-dataset

[34] pypinyin. GitHub. https://github.com/mozillazg/python-pinyin

[35] Couyun (格律校验). GitHub. https://github.com/hulbji/couyun

[36] 52诗词在线格律检测. https://www.52shici.com/zd/shi.php

[37] 搜韵网. https://www.souyun.com/

### 其他相关研究

[38] CharPoet. "Token-Free Character-Level Chinese Poetry Generation." *ACL 2024*. https://arxiv.org/abs/2401.03512

[39] PoeTone. "A Framework for Constrained Generation of Structured Chinese Songci." *AAAI*. https://arxiv.org/abs/2508.02515

[40] CCiV Benchmark. "Chinese Ci Poetry Evaluation." *arXiv*. https://arxiv.org/html/2602.14081

[41] BIPro. "Zero-shot Chinese Poem Generation via Block Inverse Prompting." *arXiv*. https://arxiv.org/html/2411.13237v1

[42] PoeLM. "A Meter- and Rhyme-Controllable Language Model for Unsupervised Poetry Generation." *EMNLP 2022 Findings*. https://aclanthology.org/2022.findings-emnlp.268/

[43] "A Simple Approach of Chinese Poetry Generation Using Pre-trained LLMs." *Asia Pacific IT Conference 2025*. https://dl.acm.org/doi/10.1145/3726101.3726121

[44] MS-SWIFT. GitHub. https://github.com/modelscope/ms-swift

[45] Hugging Face Open-R1. GitHub. https://github.com/huggingface/open-r1

[46] "Diffusion Model Alignment Using Direct Preference Optimization." *CVPR 2024*. https://openaccess.thecvf.com/content/CVPR2024/papers/Wallace_Diffusion_Model_Alignment_Using_Direct_Preference_Optimization_CVPR_2024_paper.pdf

[47] 知乎. "Qwen3 thinking和no thinking混合思考模式的讨论." https://blog.csdn.net/weixin_65514978/article/details/147659985

[48] "Long Chain-of-Thought Fine-tuning." *EMNLP 2025*. https://aclanthology.org/2025.emnlp-main.1751.pdf

[49] 对仗检测研究. https://openhumanitiesdata.metajnl.com/articles/10.5334/johd.488

[50] Jiuge (九歌) 系统. 清华大学. https://jiuge.thunlp.cn

---

## 附录 A：四个深入问题的补充调研

> 以下内容基于领域专家反馈，对原调研中的关键假设和方案进行深化。

---

### A.1 什么样的思维链是好的思维链？

这是核心设计问题。好的思维链不是"把过程写出来"，而是**让推理过程真正驱动更好的创作结果**。

#### A.1.1 好思维链 vs 坏思维链

EMNLP 2025 的研究 [51] 将思维链分解为推理树，发现好的 CoT 具备五个特征：

| 特征 | 好的思维链 | 坏的思维链 |
|------|-----------|-----------|
| **忠实性** | 推理过程真实反映决策逻辑 | 事后合理化（post-hoc rationalization），先有结论再编理由 [52] |
| **结构性** | 先规划后执行（plan-first, execute-second） | 流水账式逐字生成，无全局规划 |
| **自纠正** | 包含"Wait"式回溯 —— "等一下，这里平仄不对，换个字" | 一条路走到底，无自检无修正 |
| **长度** | 适度 —— 覆盖关键决策点即可 | 冗长但空洞 —— 研究证实更长的 CoT 反而降低质量（reversed scaling）[53] |
| **功能性** | 每一步都为最终输出提供了不可替代的信息 | 形式化的重复步骤，删去后不影响输出质量 |

#### A.1.2 诗词创作的好思维链应该长什么样

核心原则：**思维链应模拟有经验的诗人在纸上打腹稿的过程**，而非教科书式地罗列规则。

**好的思维链示例**（精简版）：

```
<think>
题目要求咏桂花，七绝，十一尤韵。

先定韵脚。十一尤：悠、秋、楼、舟、愁、流、休、游……
桂花在秋天开，"秋"可以押。结合意境，"幽"字好——
桂花香气是暗香，"幽"比"香"更贴切。
尾韵用"秋"收束，把时令和情感都兜住。

七绝仄起首句不入韵：仄仄平平平仄仄，平平仄仄仄平平。
                    平平仄仄平平仄，仄仄平平仄仄平。

第一句起兴，不入韵。"金粟枝头"——等等，"粟"是入声字，
仄声没问题，但"金粟"略俗。改用"灵根"？太生僻。
"丹桂枝头"——丹仄桂仄枝平头平……仄仄平平，
后三字要平仄仄。"香欲透"？香平欲仄透仄——平仄仄 ✓
"丹桂枝头香欲透"——仄仄平平平仄仄 ✓ 意象也对。

第二句入韵，需押"幽"。"满庭风露桂花幽"？
满仄庭平风平露仄桂仄花平幽平——仄平平仄仄平平。
"一"字位不论，这行通过。但"桂花幽"直白了点，
改"暗香幽"——暗仄香平幽平——仄平平 ✓
"满庭风露暗香幽"——仄平平仄仄平平 ✓ 韵"幽" ✓ 好。
</think>
```

**这个思维链好在哪里**：
1. **有取舍**：在"金粟"和"丹桂"之间选择，给出了理由（"金粟略俗"）
2. **有回溯**：写到"桂花幽"发现直白，改成"暗香幽"
3. **有验证**：逐字标注平仄，发现问题立即修正
4. **不冗长**：只在关键决策点展开，不逐字解释什么是平仄

**坏的思维链示例**（过度教条化）：

```
<think>
## 分析用户需求
用户要求写一首七言绝句，主题为桂花，使用十一尤韵。

## 七言绝句格律说明
七言绝句共四句，每句七个字。有四种基本格式：
仄起首句入韵式：仄仄平平仄仄平...
[...大段格律教科书式的罗列...]

## 选择韵脚
十一尤韵包含以下字：尤、邮、优、忧、悠...
[...列出整个韵部...]

## 逐字选择
第一个字应为仄声，可选"白""日""月"...
[...逐字机械枚举...]
</think>
```

**这个思维链坏在哪里**：把思维链当成教科书，大量篇幅花在模型已经"知道"的知识上，而非解决实际创作中的取舍问题。

#### A.1.3 训练数据中如何确保思维链质量

1. **质量过滤规则**：
   - 思维链中必须包含至少 1 次**回溯/修改**（"Wait"式自纠正）
   - 思维链中的平仄标注必须与最终输出一致（不能标注正确但实际输出错误）
   - 思维链长度应在 200-800 token（过短无规划，过长无效信息多）
   
2. **负样本构建**：
   - 保留一些"思维链正确但输出有小错误"的样本，在思维链中加入自检发现错误并修正的过程
   - 这教会模型**思维链的功能是纠错**，而非仅仅是装饰

3. **教师模型生成时的 prompt 策略**：
   - 要求教师模型"像诗人打腹稿一样思考，而非像教师授课一样讲解"
   - 明确禁止在思维链中"解释什么是平仄" —— 这是已知知识，不是推理过程

---

### A.2 格律检测系统：集成方寸 API

#### A.2.1 为什么荀子雅韵的格律定义有漏洞

荀子雅韵 [10] 的规则编码采用简化的平仄检测：

- 主要依赖 pypinyin 做声调映射，未充分处理**入声字**（现代普通话无入声，但平水韵中入声属仄声）
- 对仗检测依赖词性标注，未考虑**语义层面的对仗**（如"天文对地理"的门类对仗）
- 词牌覆盖有限，缺少变体处理

#### A.2.2 方寸 API（write.sjtuguoxue.space）的优势

方寸 API 提供了一套**生产级的格律检测全栈方案** [54]：

| 能力 | 方寸 API | 荀子雅韵自实现 |
|------|---------|---------------|
| 韵书支持 | 平水韵 + 词林正韵 + 中华通韵 | 仅平水韵 |
| 诗格律规则 | ~16 种标准格式 | 自编码，覆盖不全 |
| 词格律规则 | **2500+ 词牌变体** | 基本未覆盖 |
| 入声字处理 | 内置中古音系统，无需 pypinyin | 依赖 pypinyin 声调映射，入声丢失 |
| 对仗辅助 | `dictionary/search?mode=pair` 提供历史对仗统计 | 需自行实现 |
| 典故检索 | ~13,000 条典故 + 关联词 + 出处 + 用例 | 无 |
| 字频/词频 | 按语料频率排序的韵部字表 | 无 |

#### A.2.3 在训练流程中的集成位置

方寸 API 应在**三个位置**集成：

```
┌─ Phase 0: 数据合成 ─────────────────────────────┐
│  教师模型生成后，用 /api/validate_meter 自动过滤  │
│  不合格律的样本。通过率作为数据质量指标。          │
│  用 /api/dictionary/allusion 验证用典的准确性。    │
└──────────────────────────────────────────────────┘

┌─ Phase 2: GRPO 奖励函数 ────────────────────────┐
│  将 /api/validate_meter 的返回值直接编码为奖励：  │
│  - is_valid = true → 基础分 1.0                  │
│  - 每个 error → 扣分（按 error_type 加权）       │
│  - rhyme 匹配 → 加分                              │
│  - 无 warnings → 额外小奖励                       │
│  替代自实现的格律检测，消除规则编码的漏洞。        │
└──────────────────────────────────────────────────┘

┌─ Phase 4: Agentic RL（见 A.4）──────────────────┐
│  模型在 <think> 中主动调用 API 辅助创作          │
└──────────────────────────────────────────────────┘
```

#### A.2.4 作为奖励函数的具体编码

```python
import requests

def fangcun_reward(poem_text, genre="Shi", rhyme_book="Pingshuiyun",
                   target_rule=None):
    """
    用方寸 API 计算格律奖励分数
    """
    resp = requests.post(
        "https://write.sjtuguoxue.space/api/validate_meter",
        headers={"X-API-Key": API_KEY},
        json={
            "poem_text": poem_text,
            "genre": genre,
            "rhyme_book_name": rhyme_book,
            "rule_name": target_rule,
        }
    ).json()

    score = 0.0

    # 基础格式分
    if resp.get("closest_rule"):
        score += 0.2  # 能匹配到格律规则

    # 格律正确性
    errors = resp.get("errors", [])
    tone_errors = sum(1 for e in errors if e["error_type"] == "Tone")
    rhyme_errors = sum(1 for e in errors if e["error_type"] == "Rhyme")
    char_errors = sum(1 for e in errors if e["error_type"] == "Character")

    total_chars = resp["closest_rule"]["char_count"] if resp.get("closest_rule") else 28
    tone_accuracy = max(0, 1 - tone_errors / total_chars)
    score += 0.35 * tone_accuracy  # 平仄权重最大

    # 押韵正确性
    rhyme_groups = resp.get("rhyme_groups", [])
    all_same = all(g["type"] == "same" for g in rhyme_groups)
    score += 0.25 if all_same and len(rhyme_errors) == 0 else 0.10

    # 完全通过
    if resp.get("is_valid"):
        score += 0.20  # bonus

    return score  # 范围 [0, 1.0]
```

**关键优势**：将格律判定**外包给专业 API**，避免了在奖励函数中自行编码格律规则的维护成本和覆盖漏洞。GRPO 训练中每个样本调用一次 API，60 req/min 的限速在训练中可能需要注意——如果需要更高吞吐，可考虑：
- 批量缓存已验证的格律格式
- 在本地复刻核心验证逻辑（API 作为 ground truth 校准）
- 联系 API 提供方申请更高限额

---

### A.3 审美如何定义？是否配套沉淀审美打分模型？

#### A.3.1 审美的本质困难

最新研究 [55] 指出了一个深刻矛盾：

> **当前 RLHF 对齐技术本质上损害文学创作质量** —— 奖励模型偏好"自信、清晰、无歧义"的输出，而文学理论认为**模糊性（ambiguity）和不确定性（indeterminacy）是创作表达的功能需求，而非缺陷**。

这意味着：简单地用"人类偏好打分 → 训练奖励模型 → RLHF"的范式，在诗词审美上可能适得其反——模型会倾向于写"正确但平庸"的诗。

#### A.3.2 诗词审美的多维拆解

建议**不做单一审美分数**，而是拆解为可操作的子维度：

| 维度 | 可评估性 | 评估方法 | 说明 |
|------|---------|---------|------|
| **格律正确性** | 客观 | 方寸 API | 已解决 |
| **语言流畅度** | 较客观 | 困惑度 + 人工抽检 | 句读自然、不生硬 |
| **意象新颖度** | 可半自动化 | n-gram 重复率 + 与经典语料的 Jaccard 距离 | 避免"月""花""愁"高频堆砌 |
| **用典准确性** | 可自动化 | 方寸 API `/dictionary/allusion` | 典故使用是否得当 |
| **意境连贯性** | 需 LLM-Judge | 大模型评估 | 全诗是否围绕统一意境 |
| **情感深度** | 需 LLM-Judge | 大模型评估 | 是否有触动人心的力量 |
| **prompt 遵循度** | 可半自动化 | 约束覆盖率 + LLM-Judge | 是否满足用户所有要求 |

#### A.3.3 推荐方案：Rubric-Based LLM Judge + 人类校准

最新的 Rubric-ARM [56]（2026 年 2 月）提出了**交替 RL 框架**，联合训练评分标准生成器和评判器：

```
传统方案（有缺陷）：
  训练 Reward Model → 固定使用 → 容易被 reward hack

推荐方案（Rubric-Based）：
  1. 定义诗词审美评分标准（rubric）
  2. 训练 LLM-Judge 按照 rubric 打分
  3. 用人类专家标注校准 Judge
  4. Judge 的分数作为 DPO 的偏好信号
  5. 定期用新的模型输出更新 Judge（避免分布漂移）
```

**具体的诗词审美 Rubric 示例**：

```yaml
诗词审美评分标准（5分制）：

1. 意象与遣词（1-5分）：
   1分：大量套话（"明月照我心""春风拂面来"）
   3分：有部分新颖表达，但整体仍偏常规
   5分：意象鲜活独特，遣词精当，有"炼字"之妙

2. 意境营造（1-5分）：
   1分：句意零散，各句之间无统一意境
   3分：有整体意境，但前后偏差或过渡生硬
   5分：浑然一体，起承转合自然，收束有力

3. 情感表达（1-5分）：
   1分：无情感或情感虚假/堆砌
   3分：情感真实但表达直白
   5分：情感含蓄深沉，"言有尽而意无穷"

4. 用典与互文（0-5分，仅在有用典时评分）：
   0分：未用典
   3分：用典正确但嵌入生硬
   5分：用典浑然天成，有新意地化用经典
```

#### A.3.4 是否沉淀独立的审美打分模型？

**建议：是的，但分阶段。**

**第一阶段（MVP）**：用大模型（DeepSeek V3.2 / GLM-5）做 LLM-as-Judge，按上述 rubric 打分。成本较高但快速可用。

**第二阶段（沉淀）**：收集足够的 (诗, rubric各维度分数, 人类专家校正分数) 数据后，蒸馏出一个轻量审美打分模型（1-4B），可以在 DPO 和日常评估中高速使用。

**第三阶段（闭环）**：审美打分模型的分数作为 GRPO 的软奖励信号之一，与方寸 API 的硬格律奖励联合使用。但需注意 [55] 的警告 —— 对审美奖励设置**较低权重和梯度裁剪**，防止模型过度优化为"讨好评分器"而丧失创作锐度。

---

### A.4 Agentic RL：最终形态可能是一个 Agent

#### A.4.1 为什么 Agent 形态是自然演化方向

诗人创作并非一次性输出，而是一个**迭代过程**：
- 查韵书（→ `/api/rhyme/lookup`）
- 查对仗词（→ `/api/dictionary/search?mode=pair`）
- 查典故（→ `/api/dictionary/allusion`）
- 写初稿 → 检查格律（→ `/api/validate_meter`）→ 发现错误 → 修改 → 再检查

这正是**agentic thinking** 的范式：模型在 `<think>` 中主动调用工具，形成"思考-行动-观察"的循环。

#### A.4.2 Agentic RL 的技术可行性

2025-2026 年已有成熟的 Agentic RL 框架：

| 框架 | 特点 | 参考 |
|------|------|------|
| **Agent-R1** | 端到端 RL 训练 Agent，支持 GRPO/PPO/REINFORCE++，开发者只需定义工具和奖励函数 | [57] |
| **VerlTool** | RL 与工具执行完全解耦，支持 tool-integrated GRPO | [58] |
| **AgentRL** | 异步多任务 Agentic RL，在 Qwen2.5/GLM-4 上验证 | [59] |
| **AgentGym-RL** | ICLR 2026 Oral，支持渐进式 horizon 扩展 | [60] |

**核心发现**：在 Agent-R1 的实验中，**GRPO 在所有 RL 算法中表现最好**（average EM 0.3877），优于 PPO 和 RLOO [57]。

#### A.4.3 诗词创作 Agent 的 Agentic RL 设计

```
Agent 训练范式：

环境定义：
  - 工具集：方寸 API 全部 7 个端点
  - 状态：当前诗句 + 已使用的韵脚 + 剩余约束
  - 动作空间：生成文本 / 调用工具 / 修改已生成内容

思维链中的工具调用示例：

<think>
用户要求七律，十一尤韵。

[ACTION: call /api/rhyme/lookup?book=Pingshuiyun&category=十一尤]
[OBSERVATION: {"characters": ["尤","邮","优","忧","悠","秋","楼","舟"...], "total": 251}]

韵脚选"秋""楼""幽""悠"——意象适合写秋景。

先写首联：
"高楼独倚看秋色" —— 
[ACTION: call /api/char/lookup?char=倚&book=Pingshuiyun]
[OBSERVATION: {"tones": ["上"], "rhyme_categories": [{"name": "四纸", "tone_type": "Z"}]}]
"倚"是仄声 ✓

首联完成后验证：
[ACTION: call /api/validate_meter with poem_text="高楼独倚看秋色，..."]
[OBSERVATION: {"is_valid": false, "errors": [{"position": 4, "character": "看", ...}]}]

"看"字此处应为仄声，但"看"可平可仄（多音字）。
在诗中"看"作"观望"义时读平声——不对，这里需要仄声。
换"望"字：
[ACTION: call /api/char/lookup?char=望&book=Pingshuiyun]  
[OBSERVATION: {"tones": ["去"], ...}]
"望"是去声=仄 ✓ 改为"高楼独倚望秋色"。
</think>
```

#### A.4.4 训练策略

参考 VerlTool [58] 和 ToRL 的经验：

1. **Token Masking**：工具返回的 `[OBSERVATION]` 部分不计算梯度，只对模型自身生成的 token 计算 RL loss。这确保模型学习的是"何时调用工具"和"如何利用工具结果"，而非记忆工具输出。

2. **Tool-Use Reward Design**：
   - 合理调用工具（在需要查韵或验证格律时调用）→ 小正奖励
   - 不必要的工具调用（已知信息反复查询）→ 小负奖励
   - 调用工具后正确利用结果 → 中正奖励
   - 忽略工具返回的错误信息 → 负奖励

3. **渐进式 Horizon**（参考 AgentGym-RL [60]）：
   - 阶段 1：单步工具调用（只查韵部）
   - 阶段 2：多步工具调用（查韵 + 验证格律）
   - 阶段 3：完整创作循环（查韵 → 查对仗 → 写初稿 → 验证 → 修改 → 终稿）

4. **训练-推理一致性**：训练时使用方寸 API 的实际返回值（而非模拟），确保模型学会解析真实的 API 响应格式。

#### A.4.5 Agentic RL 的率控问题

方寸 API 的限速（60 req/min for validate_meter, 120 req/min for dictionary）在 GRPO 训练中是一个实际约束：

- GRPO 每个 prompt 需采样 8-16 个响应
- 每个响应可能触发 3-5 次 API 调用
- 每 batch 可能需要 100+ 次 API 调用

**缓解方案**：
- **本地缓存层**：对 `/api/char/lookup`、`/api/rhyme/lookup` 等幂等查询做本地缓存（字典/韵部信息是静态的）
- **本地格律验证器**：用方寸 API 作为 ground truth 训练一个本地的快速格律验证器，训练中用本地验证器，定期用 API 校准
- **异步调用**：使用异步 HTTP 客户端并行发送多个验证请求
- **申请高限额**：联系 API 提供方说明 RL 训练场景

#### A.4.6 最终产品形态

```
用户交互层
    │
    ▼
诗词创作 Agent（Qwen3-8B fine-tuned）
    │
    ├─ <think> 推理引擎
    │   ├─ 需求分析
    │   ├─ 工具调用（方寸 API）
    │   │   ├─ /api/rhyme/lookup → 韵部查询
    │   │   ├─ /api/dictionary/search → 对仗/词汇
    │   │   ├─ /api/dictionary/allusion → 典故
    │   │   └─ /api/validate_meter → 格律验证
    │   ├─ 创作规划
    │   ├─ 逐句生成 + 自检
    │   └─ 修改迭代
    │
    └─ 最终输出：格律严谨、有审美、遵循 prompt 的诗词
```

这个 Agent 架构的优势：
- **格律准确性有兜底**：即使模型内化的格律知识不完美，API 验证提供最终保障
- **典故使用有据可查**：通过 allusion API 确保用典准确
- **对仗有统计支撑**：pair 模式提供历史上实际使用过的对仗词组
- **可解释**：用户可以查看 `<think>` 中的创作过程，理解每个选择的理由

---

### 附录 A 参考文献

[51] "What Makes a Good Reasoning Chain? Uncovering..." *EMNLP 2025*. https://aclanthology.org/2025.emnlp-main.329.pdf

[52] "Chain-of-Thought Reasoning In The Wild Is Not Always Faithful." *arXiv:2503.08679*. https://arxiv.org/abs/2503.08679

[53] Lilian Weng. "Why We Think." 2025. https://lilianweng.github.io/posts/2025-05-01-thinking/

[54] 方寸 API. write.sjtuguoxue.space. https://write.sjtuguoxue.space/docs

[55] "LLMs Exhibit Significantly Lower Uncertainty in Creative Writing Than Professional Writers." *arXiv*. https://arxiv.org/html/2602.16162v1

[56] Rubric-ARM. "Alternating Reinforcement Learning for Rubric-Based Evaluation." *arXiv*. https://www.arxiv.org/pdf/2602.01511

[57] Agent-R1. "Training Powerful LLM Agents with End-to-End Reinforcement Learning." https://arxiv.org/html/2511.14460v1 ; GitHub: https://github.com/0russwest0/Agent-R1

[58] VerlTool. "Towards Holistic Agentic Reinforcement Learning with Tool Use." https://arxiv.org/html/2509.01055v1

[59] AgentRL. "Scaling Agentic Reinforcement Learning." https://arxiv.org/pdf/2510.04206

[60] AgentGym-RL. "Training LLM Agents for Long-Horizon Decision Making." GitHub: https://github.com/WooooDyy/AgentGym-RL ; ICLR 2026 Oral.

[61] "Rethinking Rubric Generation for Improving LLM Judge and Reward Modeling." *arXiv:2602.05125*. https://arxiv.org/abs/2602.05125v1

[62] "Training Recipes for Agentic Reinforcement Learning in LLMs: A Survey." GitHub: https://github.com/blacksnail789521/Agentic-RL-Training-Recipes

[63] OpenAI. "Evaluating chain-of-thought monitorability." https://openai.com/index/evaluating-chain-of-thought-monitorability/

---

## 附录 B：训练数据合成 —— 正推与反推双链路详解

> 核心思路：正推（从意图到诗）覆盖**当代用户的真实需求分布**，反推（从诗到意图）覆盖**古典诗词的真实质量分布**。两条链路互补，前者解决 prompt 多样性，后者解决输出质量天花板。

---

### B.1 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                    训练数据合成管线                           │
│                                                             │
│  ┌─────────────────────┐   ┌──────────────────────────┐    │
│  │   正推链路            │   │   反推链路                │    │
│  │   Forward Path       │   │   Reverse Path           │    │
│  │                     │   │                          │    │
│  │  创作意图分类体系     │   │  古人名作语料库           │    │
│  │       │             │   │       │                  │    │
│  │       ▼             │   │       ▼                  │    │
│  │  Prompt 模板生成     │   │  反向 Prompt 生成         │    │
│  │       │             │   │  （Recaptioning）         │    │
│  │       ▼             │   │       │                  │    │
│  │  Evol-Instruct      │   │       ▼                  │    │
│  │  复杂度递进          │   │  约束提取 + 意图倒推      │    │
│  │       │             │   │       │                  │    │
│  │       ▼             │   │       ▼                  │    │
│  │  教师模型生成        │   │  教师模型补全 thinking    │    │
│  │  (prompt → think    │   │  (poem → think → prompt) │    │
│  │   → poem)           │   │                          │    │
│  └──────────┬──────────┘   └────────────┬─────────────┘    │
│             │                           │                   │
│             ▼                           ▼                   │
│         ┌───────────────────────────────────┐               │
│         │       质量过滤与交叉验证           │               │
│         │  方寸 API 格律验证 + 思维链质检     │               │
│         │  去重 + 难度标注 + 数据配比         │               │
│         └───────────────────────────────────┘               │
└─────────────────────────────────────────────────────────────┘
```

---

### B.2 正推链路：从创作意图到诗词

#### B.2.1 创作意图分类体系

基于古典诗词题材研究 [64] 和现代用户需求分析，构建三级分类：

**第一级：题材大类（11类）**

| 编号 | 题材 | 经典代表 | 现代映射场景 |
|------|------|---------|-------------|
| 1 | 送别怀人 | 王维《送元二使安西》 | 毕业季、朋友远行、工作调动 |
| 2 | 羁旅思乡 | 李白《静夜思》 | 异乡打工、留学、出差 |
| 3 | 边塞征战 | 王昌龄《出塞》 | 军旅题材、英雄叙事 |
| 4 | 山水田园 | 王维《山居秋暝》 | 旅游打卡、归隐心境、田园生活 |
| 5 | 咏史怀古 | 杜牧《赤壁》 | 参观古迹、历史感怀 |
| 6 | 咏物言志 | 于谦《石灰吟》 | 以物喻人、品格表达 |
| 7 | 爱情闺怨 | 李商隐《无题》 | 恋爱表白、相思、纪念日 |
| 8 | 感怀抒志 | 苏轼《定风波》 | 人生感悟、挫折激励 |
| 9 | 即景抒情 | 杜甫《春望》 | 节气节日、即兴创作 |
| 10 | 哲理禅趣 | 苏轼《题西林壁》 | 道理阐发、禅意表达 |
| 11 | 赠答唱和 | 白居易《问刘十九》 | 朋友圈互动、诗词赠友 |

**第二级：情感基调（6类）**

| 基调 | 意境关键词 | 说明 |
|------|-----------|------|
| 豪放壮阔 | 雄浑、壮丽、辽阔、苍茫 | 气势磅礴的英雄气概 |
| 清新淡远 | 清幽、明净、恬淡、雅致 | 山水田园的宁静美 |
| 沉郁悲凉 | 萧瑟、凄凉、孤寂、肃杀 | 忧国忧民的深沉情感 |
| 婉约缠绵 | 柔美、细腻、含蓄、缱绻 | 爱情离别的幽微情思 |
| 旷达超脱 | 洒脱、自在、豁达、通透 | 看破世事的智慧从容 |
| 激昂慷慨 | 奋发、刚健、昂扬、热烈 | 建功立业的壮志豪情 |

**第三级：技法约束（可组合）**

| 约束类型 | 选项示例 |
|---------|---------|
| 体裁 | 五绝、七绝、五律、七律、词（指定词牌） |
| 韵部 | 平水韵具体韵部（一东、二冬……） |
| 意象要求 | 必须包含某意象（月、柳、梅……） |
| 用典要求 | 化用某典故（折桂、庄周梦蝶……） |
| 手法要求 | 比兴、对比、虚实结合、借景抒情…… |
| 结构要求 | 起承转合模式、先景后情、卒章显志…… |
| 风格模仿 | 模仿某诗人风格（李白豪放、杜甫沉郁……） |

#### B.2.2 Prompt 生成的组合爆炸策略

用三级分类做**笛卡尔积采样**，系统性覆盖需求空间：

```python
# 伪代码：Prompt 生成器
import itertools, random

themes = ["送别怀人", "山水田园", "咏物言志", ...]  # 11 类
moods = ["豪放壮阔", "清新淡远", "沉郁悲凉", ...]   # 6 类
forms = ["五绝", "七绝", "五律", "七律"]             # 4 类基础体裁

# 难度级别对应的约束数量
difficulty_levels = {
    "L1_简单": 1,      # 仅指定题材
    "L2_基础": 2,      # 题材 + 体裁
    "L3_中等": 3,      # 题材 + 体裁 + 韵部
    "L4_进阶": 4,      # + 情感基调
    "L5_复杂": 5,      # + 意象要求
    "L6_专家": 6,      # + 用典/手法/风格
    "L7_极限": 7+,     # 全约束 + 矛盾调和
}

# 生成不同难度的 prompt
def generate_prompt(difficulty):
    theme = random.choice(themes)
    if difficulty == "L1_简单":
        return f"请以"{theme}"为主题，写一首诗。"
    elif difficulty == "L3_中等":
        form = random.choice(forms)
        rhyme = random.choice(get_rhyme_categories())
        return f"请写一首{form}，主题为{theme}，使用平水韵"{rhyme}"韵。"
    elif difficulty == "L6_专家":
        form = random.choice(forms)
        rhyme = random.choice(get_rhyme_categories())
        mood = random.choice(moods)
        imagery = random.sample(imagery_pool, 2)
        allusion = random.choice(allusion_pool)
        technique = random.choice(techniques)
        return (f"请写一首{form}，主题为{theme}。要求：\n"
                f"1. 使用平水韵"{rhyme}"韵\n"
                f"2. 整体意境{mood}\n"
                f"3. 必须融入"{imagery[0]}"和"{imagery[1]}"意象\n"
                f"4. 化用"{allusion}"典故\n"
                f"5. 运用{technique}手法\n")
    # ...
```

**关键设计**：

- **难度分布**：L1-L3 占 40%（基础训练），L4-L5 占 35%（核心能力），L6-L7 占 25%（拉开差距）
- **不合理约束**：故意包含 5-10% 的矛盾约束（如要求"豪放壮阔"写"闺怨"），训练模型在 `<think>` 中识别并调和矛盾
- **现代场景注入**：将传统题材映射到当代场景（"毕业季的送别诗""中秋节的思乡词"），提升实用性

#### B.2.3 Evol-Instruct 诗词版：复杂度递进

借鉴 WizardLM 的 Evol-Instruct [65] 方法，定义诗词特有的**五种复杂化操作**：

| 操作 | WizardLM 原版 | 诗词版 | 示例 |
|------|-------------|--------|------|
| **添加约束** | 增加 1 个限制条件 | 增加格律/意象/用典约束 | "写咏梅诗" → "写咏梅诗，用七绝，一东韵，须含'暗香'意象" |
| **深化主题** | 扩展探究深度 | 要求多层次情感 | "写送别诗" → "写送别诗，表面豁达实则不舍，结尾翻转为对友人前途的祝福" |
| **具体化** | 抽象→具体 | 泛指→特定场景 | "写春天的诗" → "写清明节在西湖边遇雨的即景诗" |
| **增加推理步骤** | 要求多步推理 | 要求创作过程约束 | "写诗" → "先选韵部并说明理由，再规划四句的意象递进关系，最后创作" |
| **复杂化输入** | 加入结构化数据 | 提供参考诗/反面示例 | "写咏月诗" → "写一首咏月诗，要求与李白《静夜思》的角度完全不同，不可出现'床前''故乡'等意象" |

**迭代流程**：

```
种子 Prompt（L1-L2）
    │
    ├─ 随机选择 1-2 种复杂化操作
    │
    ▼
进化 Prompt（L3-L4）
    │
    ├─ 再次随机复杂化
    │
    ▼
高阶 Prompt（L5-L7）
    │
    ├─ 质量过滤：剔除不合理或过于拗口的 prompt
    │
    ▼
最终 Prompt 池
```

---

### B.3 反推链路：从古人名作到创作意图

#### B.3.1 核心思想：诗词版 Recaptioning

DALL-E 3 的突破性发现 [66]：用**合成的高质量描述**替代原始 alt-text 重新标注训练图像后（95% 合成 + 5% 原始），图像生成质量和 prompt 遵循能力大幅提升。

将此思路迁移到诗词：

```
图像生成                          诗词生成
─────────                        ─────────
图像 → Recaptioning → 描述性 prompt    古诗 → 反向 Prompt 生成 → 创作指令
   用 BLIP/Florence 做 captioning        用 LLM 做"诗词赏析→指令生成"
   95% 合成 + 5% 原始 caption           95% 合成指令 + 5% 人工指令
```

#### B.3.2 反推管线的具体步骤

**Step 1：选取高质量古诗语料**

从以下来源精选名作：

| 来源 | 数量 | 特点 |
|------|------|------|
| 唐诗三百首 | ~310首 | 经典中的经典，覆盖主要体裁 |
| 宋词三百首 | ~300首 | 词的精华 |
| 全唐诗精选 | ~5,000首 | 扩大覆盖面，含冷门佳作 |
| 全宋诗精选 | ~3,000首 | 宋诗有别于唐诗的特质 |
| 历代名家名篇 | ~2,000首 | 先秦至清的代表作 |

**Step 2：多维度分析（结构化赏析）**

对每首诗，用教师模型生成结构化分析：

```json
{
  "poem": "白日依山尽，黄河入海流。欲穷千里目，更上一层楼。",
  "author": "王之涣",
  "title": "登鹳雀楼",
  "analysis": {
    "form": "五言绝句",
    "tonal_pattern": "仄仄平平仄，平平仄仄平。仄平平仄仄，仄仄仄平平。",
    "rhyme": {"book": "平水韵", "category": "十一尤", "chars": ["流", "楼"]},
    "theme": "即景抒情 + 哲理",
    "mood": "豪放壮阔",
    "imagery": ["白日", "山", "黄河", "海", "楼"],
    "techniques": ["对偶（首联）", "借景抒情", "卒章显志"],
    "structure": {
      "起": "白日依山尽 —— 远景、西望、时间维度",
      "承": "黄河入海流 —— 远景、东望、空间维度，与首句形成对偶",
      "转": "欲穷千里目 —— 从写景转入抒怀，'欲'字引领转折",
      "合": "更上一层楼 —— 以行动作结，蕴含积极进取的哲理"
    },
    "emotion": "开阔壮丽的自然景象引发积极进取的人生感悟",
    "artistic_merit": "以极简的语言描绘极壮阔的景象，最后两句超越写景成为千古哲理名句"
  }
}
```

**Step 3：从分析倒推用户 Prompt**

关键操作：根据分析结果，**逆向构造"如果用户想要得到这首诗，他会怎么提需求"**。

同一首诗可以倒推出多个不同难度的 prompt：

```
原诗：王之涣《登鹳雀楼》

L2 Prompt（基础）：
  "请写一首关于登楼远眺的五言绝句。"

L4 Prompt（进阶）：
  "请写一首五言绝句，主题为登高望远。要求使用平水韵十一尤韵，
   意境开阔壮丽，结尾需蕴含积极向上的哲理。"

L6 Prompt（专家）：
  "请写一首五言绝句，描写登上高楼远眺壮阔河山的场景。要求：
   1. 平水韵十一尤韵
   2. 首联对偶，分别从时间和空间两个维度展现自然宏大
   3. 转句从写景过渡到抒怀，不可生硬
   4. 结句以具体行动暗含'人应不断进取'的哲理
   5. 全诗不超过20字但要呈现千里视野的壮阔感
   6. 风格参考盛唐边塞诗人的阔达气象"
```

**Step 4：教师模型补全 Thinking 过程**

至此我们有了 `(prompt, poem)` 对，但还缺少 `<think>` 思维链。有两种补全策略：

**策略 A：正向生成 thinking（推荐）**

给教师模型完整的 prompt 和目标 poem，要求它"假设自己是诗人，回顾创作这首诗的思维过程"：

```
System: 你是一位诗词大师。以下给出了一个创作要求和最终作品。
请在 <think> 标签中还原创作这首诗时的思维过程，包括：
韵部选择理由、意象规划、逐句构思中的取舍与自检。
不要写教科书式的讲解，要像诗人打腹稿一样思考。

User: 
创作要求：[L4 prompt]
最终作品：白日依山尽，黄河入海流。欲穷千里目，更上一层楼。
```

**策略 B：反向推理 thinking（适用于名篇）**

直接让教师模型读诗、赏析、然后倒推"如果要写出这样的诗，应该如何思考"：

```
System: 阅读以下古诗名篇，然后：
1. 从格律、意象、意境、手法、情感五个维度深度赏析
2. 倒推这首诗的创作思维过程——诗人在下笔前可能如何构思
3. 基于赏析结果，生成3个不同难度的创作指令（prompt），
   使得一个高水平诗人按照这些指令创作，有可能写出类似水准的作品
```

#### B.3.3 反推的独特优势

1. **自动覆盖质量分布**：古人名作天然处于质量金字塔顶端，反推的训练数据自带高审美标杆

2. **挖掘隐性知识**：
   - 很多诗词技巧是隐性的（如王之涣用"白日"而非"夕阳"——"白日"更宏大壮阔）
   - 反推过程中的赏析步骤会**将隐性美学知识显性化**为 thinking 内容

3. **天然的多样性**：
   - 不同诗人、不同朝代、不同题材自然覆盖了极广的风格空间
   - 无需人工设计"风格多样性"

4. **类比图像生成中的经验**：
   - DALL-E 3 用 recaptioning 后模型在 prompt 遵循上有 64.3% 的提升 [66]
   - 关键因素：高质量的合成描述 >> 原始低质量 alt-text
   - 对应到诗词：精心倒推的创作指令 >> 简单的"写一首关于X的诗"

---

### B.4 两条链路的配比与融合

#### B.4.1 建议配比

| 数据来源 | 比例 | 数量（假设总量 15K） | 核心价值 |
|---------|------|-------------------|---------|
| 正推 L1-L3（简单-中等） | 25% | ~3,750 | 基础格律训练 |
| 正推 L4-L5（进阶-复杂） | 20% | ~3,000 | prompt 遵循训练 |
| 正推 L6-L7（专家-极限） | 10% | ~1,500 | 复杂约束处理 |
| 反推：名作倒推 | 30% | ~4,500 | 审美天花板 + 隐性知识 |
| 反推：名作分析（纯赏析） | 10% | ~1,500 | 格律知识内化 |
| 负样本（含错误的自检修正） | 5% | ~750 | 自纠错能力 |

#### B.4.2 DALL-E 3 启示：合成 vs 原始配比

DALL-E 3 使用 **95% 合成 caption + 5% 原始 caption** 的配比 [66]。但诗词场景有所不同：

- 图像的 alt-text 质量极低，故需几乎全部替换
- 诗词的"原始数据"（古人名作）质量极高，不需要替换，需要**补全 prompt 和 thinking**
- 建议保留 5-10% 的**人工标注数据**（人类诗词专家撰写的 prompt + thinking），用于校准模型行为

#### B.4.3 去重与多样性保证

```
去重策略：
1. Prompt 层面：计算 prompt 之间的 ROUGE-L 相似度，阈值 > 0.7 的去重
2. Output 层面：确保同一韵部/题材/体裁组合不超过 5% 的数据量
3. Thinking 层面：检查思维链中的关键决策点是否雷同

多样性检查：
1. 题材覆盖率：确保 11 个大类都有 ≥5% 的数据
2. 难度均匀性：L1-L7 各级别都有充足样本
3. 韵部覆盖率：平水韵 30 个平声韵部至少各出现 10 次
4. 诗人/朝代覆盖率（反推链路）：不过度集中于李白杜甫
```

---

### B.5 端到端数据合成示例

#### B.5.1 正推示例（L5 复杂度）

**Step 1：Prompt 生成**

```
组合采样：
  题材 = 咏物言志
  情感 = 旷达超脱
  体裁 = 七言绝句
  约束 = [韵部:十一尤, 意象:竹, 手法:托物言志]
```

生成的 Prompt：
> 请写一首七言绝句咏竹。要求使用平水韵"十一尤"韵，通过描写竹子的特质表达虚怀若谷、不畏风雨的品格。意境旷达超脱，采用托物言志手法。

**Step 2：教师模型生成**

```xml
<think>
咏竹，七绝，十一尤韵。托物言志，写竹的品格。

十一尤韵脚选择：秋、幽、悠、修、流、休……
"修"——竹本修长；"幽"——竹林清幽；"悠"——悠然自得。
韵脚用"修""幽""悠"中选，结尾收在"悠"字好——意境开阔。

七绝仄起首句入韵：仄仄平平仄仄平，平平仄仄仄平平。
                  平平仄仄平平仄，仄仄平平仄仄平。

首句入韵。"凌云直节本清修"——
凌平云平直仄节仄本仄清平修平。
等等，"凌云"是平平，第一二字应仄仄。
改"劲节凌云"——劲仄节仄凌平云平——仄仄平平 ✓
后三字要仄仄平："自清修"——仄平平——不对，要仄仄平。
"见清修"？"见"可做仄声。见仄清平修平——仄平平，还是不对。
换思路："不须修"——仄平平——第五字不论。
"劲节凌云不自修"——仄仄平平仄仄平 ✓ 韵"修" ✓

但"不自修"语义怪。意思是竹子天生劲节，无需修饰。
可以，"不自修"=不假修饰，天然如此。好。

第二句："虚心"是竹的核心意象。
"虚心常抱岁寒幽"——平平平仄仄平平 ✓ 韵"幽" ✓
"虚心"双关：竹子中空/谦虚。"岁寒"化用"岁寒三友"典故。妙。

第三句不入韵。
"任尔东西南北风"——这是郑板桥的，不能用。换个角度。
写竹面对风雨的态度。
"千磨万击还从容"——还是仿郑板桥。
自己来："纵遇霜刀浑不惧"——仄仄平平平仄仄 ✓ 
"霜刀"意象有力，"浑不惧"三字掷地有声。

第四句收束，要扣"旷达超脱"。
"一枝高挂白云悠"——仄平平仄仄平平 ✓ 韵"悠" ✓
"一枝高挂"——竹梢直入云端；"白云悠"——超脱物外之境。收得好。

全诗：
劲节凌云不自修，虚心常抱岁寒幽。
纵遇霜刀浑不惧，一枝高挂白云悠。

自检：
- 平仄格式 ✓（逐字已验）
- 押韵：修、幽、悠——均属十一尤 ✓
- 托物言志 ✓（竹→品格）
- 旷达超脱 ✓（尾句"白云悠"）
- 意象"竹" ✓
</think>

劲节凌云不自修，虚心常抱岁寒幽。
纵遇霜刀浑不惧，一枝高挂白云悠。
```

**Step 3：方寸 API 验证**

调用 `/api/validate_meter` 检查格律 → 通过 → 入库。

#### B.5.2 反推示例

**Step 1：选取名作**

李商隐《锦瑟》：
> 锦瑟无端五十弦，一弦一柱思华年。
> 庄生晓梦迷蝴蝶，望帝春心托杜鹃。
> 沧海月明珠有泪，蓝田日暖玉生烟。
> 此情可待成追忆，只是当时已惘然。

**Step 2：教师模型分析**

```json
{
  "form": "七言律诗",
  "rhyme": {"book": "平水韵", "category": "一先", "chars": ["弦","年","鹃","烟","然"]},
  "theme": "感怀抒情（追忆华年，感叹往事如梦）",
  "mood": "婉约缠绵、朦胧迷离",
  "imagery": ["锦瑟", "蝴蝶", "杜鹃", "沧海", "珠泪", "蓝田", "烟玉"],
  "techniques": ["用典（庄周梦蝶、望帝啼鹃、沧海珠泪、蓝田暖玉）",
                  "对仗（颔联颈联）", "借典抒情", "朦胧意境"],
  "structure": {
    "起": "以锦瑟起兴，引出对华年的追思",
    "承": "庄周梦蝶——虚幻迷离；望帝杜鹃——至情化鸟",
    "转": "沧海珠泪——美好事物的哀愁；蓝田烟玉——可望不可即",
    "合": "直抒'此情可待成追忆'，收束于惘然若失的感伤"
  },
  "artistic_merit": "全诗以典故串联迷离意境，情感层层递进却始终朦胧，"
                    "千年来众说纷纭的主旨恰恰成就了其永恒的诗意——"
                    "正是'模糊性'而非'清晰性'构成了最高级的诗歌审美"
}
```

**Step 3：倒推多难度 Prompt**

```
L3 Prompt：
  "请写一首七言律诗，抒发对逝去年华的追忆与惘然，
   使用平水韵一先韵。"

L5 Prompt：
  "请写一首七言律诗。要求：
   1. 平水韵一先韵
   2. 主题为追忆往事，情感基调朦胧迷离、婉约缠绵
   3. 颔联颈联严格对仗
   4. 全诗至少使用三个经典典故
   5. 意境要'可望不可即'——美好但无法触及的哀愁"

L7 Prompt（极限）：
  "请写一首七言律诗，表达对过往岁月的追忆。要求：
   1. 平水韵一先韵，首句入韵
   2. 首联以一个具体物象起兴，由物及情
   3. 颔联颈联严格对仗，各用一个典故，典故需要暗示'虚幻/不可得'的主题
   4. 四个典故之间形成情感递进：迷离→至情→哀愁→飘渺
   5. 尾联从间接抒情转为直抒胸臆，但最后三字要留有余味
   6. 整体意境追求'朦胧美'——让读者感受到强烈情感但无法确切说出是什么
   7. 风格参考晚唐诗风，绮丽而深沉"
```

**Step 4：用策略 A 补全 thinking**

将 L5 prompt + 原诗 交给教师模型，要求还原创作思维过程。

---

### B.6 质量控制管线

```
生成数据
    │
    ▼
┌─ 自动化过滤（第一轮） ──────────────────────┐
│  1. 方寸 API /validate_meter → 格律检查       │
│  2. <think> 标签完整性检查                    │
│  3. 字数/行数格式检查                         │
│  4. 韵脚是否属于指定韵部                       │
│  5. thinking 中的平仄标注与实际输出一致性       │
│  过滤率预期：40-60% 保留                      │
└──────────────────────────────────────────────┘
    │
    ▼
┌─ 思维链质检（第二轮） ──────────────────────┐
│  1. thinking 是否包含 ≥1 次回溯/修改           │
│  2. thinking 长度是否在 200-800 token          │
│  3. thinking 中是否有教科书式废话（关键词过滤）  │
│  4. thinking 中的决策是否在最终输出中得到体现    │
│  过滤率预期：70-80% 保留                       │
└──────────────────────────────────────────────┘
    │
    ▼
┌─ Prompt 遵循度检查（第三轮） ────────────────┐
│  用 LLM-as-Judge 检查：                       │
│  1. 用户指定的题材是否得到体现                  │
│  2. 指定的意象/典故是否出现                     │
│  3. 指定的情感基调是否匹配                      │
│  4. 所有显式约束的覆盖率                        │
│  过滤率预期：80-90% 保留                       │
└──────────────────────────────────────────────┘
    │
    ▼
┌─ 人工抽检（第四轮，5-10%） ─────────────────┐
│  诗词专家审查：                                │
│  1. 审美质量打分（1-5）                        │
│  2. thinking 的自然度和有用度                   │
│  3. 标注"特别好"和"有问题"的样本               │
│  输出：人工反馈用于迭代改进 prompt 模板         │
└──────────────────────────────────────────────┘
```

**总预期**：生成 30K-50K 条原始数据 → 过滤后保留 10K-15K 条高质量训练样本。

---

### B.7 Instruction Backtranslation 的迭代升级

借鉴 Meta 的 Humpback 方法 [67]，可以做**迭代式数据质量提升**：

```
第 0 轮：用教师模型生成初始数据集 D₀
    │
    ▼
第 1 轮：用 D₀ 微调学生模型 M₁
    │
    ├─ M₁ 生成新的诗词
    ├─ 用方寸 API 评分 + LLM-Judge 评分
    ├─ 选出最好的 20% 作品
    ├─ 对这些作品做反推（生成更好的 prompt + thinking）
    │
    ▼
第 2 轮：用 D₀ ∪ D₁ 微调 M₂
    │
    ├─ M₂ 的能力 > M₁
    ├─ M₂ 的输出可以产生更高质量的反推数据
    │
    ▼
第 N 轮：收敛
```

关键改进 [68]：在标准 backtranslation 基础上，加入**改写步骤**（rewriting） —— 用对齐后的大模型改写学生模型的输出，结合原始文本和 backtranslated 指令，进一步提升数据质量。这对应于：让教师模型在保持学生模型的创意想法的同时，修正其格律错误和审美不足。

---

### 附录 B 参考文献

[64] 知乎. "2021高三必看：诗歌题材分类." https://zhuanlan.zhihu.com/p/356895868 ; 维基百科. "中国古典诗词." https://zh.wikipedia.org/zh-hans/中國古典詩詞 ; TCCI 2014. "唐诗题材自动分类研究." http://tcci.ccf.org.cn/conference/2014/papers/212.pdf

[65] WizardLM. "Empowering Large Pre-Trained Language Models to Follow Complex Instructions." *ICLR 2024*. https://arxiv.org/abs/2304.12244 ; Auto Evol-Instruct: https://huggingface.co/posts/WizardLM/574698793995338

[66] DALL-E 3. "Improving Image Generation with Better Captions." OpenAI. https://cdn.openai.com/papers/dall-e-3.pdf ; 解读: https://dalle3.org/Whats-New-in-DALLE-3-How-Recaptioning-Unlocked-Better-Image-Generation-2058

[67] Meta. "Self-Alignment with Instruction Backtranslation." *ICLR 2024*. https://arxiv.org/abs/2308.06259

[68] "Better Alignment with Instruction Back-and-Forth Translation." *EMNLP 2024 Findings*. https://aclanthology.org/2024.findings-emnlp.777/

[69] Reverse Prompt Engineering. "A Zero-Shot, Genetic Algorithm Approach." *EMNLP 2025*. https://arxiv.org/abs/2411.06729

[70] "Recap-DataComp-1B: What If We Recaption Billions of Web Images with LLaMA-3?" *ICML 2025*. https://openreview.net/forum?id=Hntp7s2YfF

[71] Harvard Dataverse. "A thematic classification dataset for Classical Chinese poetry." https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/6QJ7RK

[72] "Shades of Grey: Quantifying 18 Aesthetic Moods in Classical Chinese Poetry." 2025. (NLP-based aesthetic mood clustering)

[73] Distilabel. "Create an Evol-Instruct Dataset." https://argilla-io.github.io/distilabel/0.6.0/tutorials/create-evol-instruct-dataset/

[74] EasyInstruct Framework. *ACL 2024*. https://github.com/zjunlp/EasyInstruct
