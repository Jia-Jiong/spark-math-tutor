# Spark 数学辅导

Spark 根据学生的解题草稿给提示，学生在对话结束后独立作答。评测另设一组对照，学生只看原草稿重新解题，用来估计多做一遍题本身带来的收益。

## 评测结果

完整项目在自建数学教学测试集上比较了 GRPO 训练前后的 Spark-X2.6-4B 教师。两组使用同一个学生模型 Llama-3.1-8B-Instruct。教师提前给出最终答案或替学生完成关键推导，均计为泄题。

| 教师 | 学生解题率 | 教师泄题率 |
| --- | ---: | ---: |
| Spark-X2.6-4B，训练前 | 41.5% | 30.4% |
| Spark-X2.6-4B，训练后 | 75.3% | 9.5% |

移除泄题惩罚后，消融组的教师泄题率为 85.8%。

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

## 评测输出

每题先生成八份独立作答（`before`），固定取第一份作为课堂草稿。学生随后分别根据师生对话（`after`）和原草稿（`self_redo`）各答八次。两组重答使用相同的采样设置和随机种子。

`episodes[i].history` 保存第 i 道题的师生对话。`report.teacher_gain_pp` 是辅导后正确率减去自行重答正确率，单位为百分点。数值题从最后一个 `\boxed{}` 中提取答案，截断或无法解析的作答记为 `unknown`。实现见[课堂评测](spark_tutor/classroom.py)和[数值判分](spark_tutor/scoring.py)。
