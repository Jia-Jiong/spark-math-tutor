# Spark 数学辅导

Spark 根据学生的解题草稿给提示，学生在对话结束后独立作答。评测另设一组对照，学生只看原草稿重新解题，用来估计多做一遍题本身带来的收益。

## 🚀 项目背景

把语言模型用作数学教师，需要衡量它对学生解题过程的影响。学生在课后答对一道题，可能是提示帮他找到了推理中的缺口，也可能是教师已经给出了关键步骤。即使没有教师参与，学生再做一遍也有机会自行纠错。单看课后正确率，很难把这几种因素区分开。

Spark 关注多轮辅导中教师该在什么时候介入、给多少提示。项目用同一学生模型的独立重答作为参照，衡量教师带来的额外收益，再按对话顺序检查关键推导最先由谁完成。这样，教师替学生做题的代价也能反映在策略优化中。

### 模型与实现

| 角色 | 项目摘要列出的模型 | 在项目中的工作 |
| --- | --- | --- |
| 教师 | Spark-X2.6-4B | 读取草稿，逐轮给出提示。GRPO 更新教师参数。 |
| 学生 | Llama-3.1-8B-Instruct | 写初稿、回应提示、课后独立解题。比较教师版本时固定学生。 |
| 训练裁判 | Qwen3.8-27B | 阅读师生对话，判断泄题和教学风格，为教师提供奖励信号。 |

公开评测工具用 Python 编排课堂，通过独立的 Chat Completions 端点调用教师和学生。数学正确性由程序从最终答案中提取数值，并用分数精确比较。要检查教师哪句话泄了题，可另接审阅模型，它会返回判断和引用的对话依据。见[端点客户端](spark_tutor/endpoint.py)和[泄题审阅](spark_tutor/judge.py)。

### 训练核心

[`spark_tutor/learning/`](spark_tutor/learning/)包含可单独复用的实现。师生对话用作完整上下文，计算策略损失时只取教师生成的位置。裁判投票按课堂轨迹 ID 对齐，决定扣分所需的票已齐时就停止请求。

- [教师 token 打分](spark_tutor/learning/spark_logps.py)和 [GRPO 损失](spark_tutor/learning/surrogate.py)使用 PyTorch。
- [裁判投票调度](spark_tutor/learning/judge_schedule.py)、[轨迹匹配](spark_tutor/learning/trajectory_ids.py)和[收益分配](spark_tutor/learning/teaching_signal.py)独立于训练启动流程。
- [检查点校验](spark_tutor/learning/policy_snapshot.py)用 PyTorch 和 safetensors 比对模型配置及权重，检查用于恢复训练的模型是否与发布副本一致。

## 评测结果

完整项目在自建数学教学测试集上比较了 GRPO 训练前后的 Spark-X2.6-4B 教师。两组使用同一个学生模型 Llama-3.1-8B-Instruct。教师提前给出最终答案或替学生完成关键推导，均计为泄题。

| 教师 | 学生解题率 | 教师泄题率 |
| --- | ---: | ---: |
| Spark-X2.6-4B，训练前 | 41.5% | 30.4% |
| Spark-X2.6-4B，训练后 | 75.3% | 9.5% |

移除泄题惩罚后，消融组的教师泄题率为 85.8%。

上表和消融数值沿用项目摘要。完整测试集、逐题答卷和对应的裁判票未随本仓库发布，因此无法用这里的示例题复算这些百分比。

## 运行评测

在仓库根目录运行，需要 Python 3.10+。以下命令使用预设的师生回复，可以离线查看一堂课的对话和判分结果。

```bash
python3 -m spark_tutor demo > demo.json
```

使用真实模型时，将命令中的模型名换成各自端点提供的名称。题目格式见[示例题目](examples/questions.json)。

```bash
python3 -m spark_tutor evaluate --questions examples/questions.json \
  --teacher-url http://127.0.0.1:8000/v1 --teacher-model teacher-id \
  --student-url http://127.0.0.1:8001/v1 --student-model student-id
```

端点需支持 Chat Completions、`n`、`seed` 和 vLLM 风格的采样参数。可选的 `--judge-url` 和 `--judge-model` 启用泄题审阅。裁判根据题目、参考答案和课堂对话给出两次判断，每次附上依据。

### 配对比较两个教师

同一题的两位教师共用学生初稿，无教师重答只生成一次。`paired` 报告两组教师的课后正确率差、逐题胜负和平局数。置信区间按题重采样，保留同题八次作答之间的关联。

```bash
python3 -m spark_tutor compare --questions examples/questions.json \
  --baseline-url http://127.0.0.1:8000/v1 --baseline-model baseline-id \
  --candidate-url http://127.0.0.1:8000/v1 --candidate-model candidate-id \
  --student-url http://127.0.0.1:8001/v1 --student-model student-id
```

## 评测输出

每题先生成八份独立作答（`before`），固定取第一份作为课堂草稿。学生随后分别根据师生对话（`after`）和原草稿（`self_redo`）各答八次。两组重答使用相同的采样设置和随机种子。

`episodes[i].history` 保存第 i 道题的师生对话。`report.teacher_gain_pp` 是辅导后正确率减去自行重答正确率，单位为百分点。数值题从最后一个 `\boxed{}` 中提取答案，截断或无法解析的作答记为 `unknown`。实现见[课堂评测](spark_tutor/classroom.py)和[数值判分](spark_tutor/scoring.py)。

### 🔎 离线示例的实际输出

运行上面的 `demo` 命令后，可以从本机的 `demo.json` 里读出三组计数。

```bash
python3 - <<'PY'
import json
with open("demo.json") as f:
    report = json.load(f)["report"]
for group in ("before", "self_redo", "after"):
    print(group, report[group]["correct"], "/", report[group]["n"])
PY
```

```text
before 0 / 16
self_redo 0 / 16
after 16 / 16
```

两道示例题每组各答八次。[演示学生](spark_tutor/demo.py)按预设逻辑答题，收到指定的单位换算提示后，回答从 105 变为 150。这组计数用于检查分组和判分流程。
