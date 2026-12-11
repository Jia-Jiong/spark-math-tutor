# Spark 数学辅导 · Spark Math Tutor

中英双语的多轮数学辅导与评测工具。教师根据同一份学生草稿给提示，学生最后独立作答。另设一组不看教师提示、只根据草稿重答的对照，区分辅导后的变化和学生再做一次本身带来的变化。教师、学生和可选的审阅模型可分别配置。

## 快速运行

使用 Python 3.10 或更新版本，仅依赖标准库。从仓库根目录执行：

```bash
python3 -m spark_tutor demo > /tmp/spark-demo.json
python3 -m unittest discover -s tests -v
```

演示用两个自编短题和预设模型回复，实际运行课堂、对照重答和判分代码。演示报告不代表任何模型的效果。

## 连接模型端点

```bash
python3 -m spark_tutor evaluate --questions examples/questions.json \
  --teacher-url http://127.0.0.1:8000/v1 --teacher-model teacher-id \
  --student-url http://127.0.0.1:8001/v1 --student-model student-id > /tmp/spark-eval.json
```

端点使用 OpenAI 兼容的 Chat Completions（推理端应支持 `n`、`seed` 和 vLLM 风格的采样字段）。鉴权可通过 `SPARK_TEACHER_TOKEN`、`SPARK_STUDENT_TOKEN`、`SPARK_JUDGE_TOKEN` 本地配置。参考答案默认不发给教师；另支持只给教师发送匹配状态（`--reference status`），或发送参考值（`--reference answer`）。这两个模式都不会把参考值直接放进学生请求；教师仍可能复述参考值，可用独立审阅检查。

- **现场课堂：** 中英文教师提示，按轮交替，识别教师的结束标记并从学生视图中去除内部控制文本。
- **配对评测：** 每题各生成八份课前、课后和无教师重答答卷；后两组共享采样设置、随机种子和起始草稿。报告分别列出课前差值、相对重答的差值、草稿正误分组及无法判分量。
- **可核验判分：** 对最终 `\boxed{}` 中的整数、小数、分数和百分数做精确比较；截断或无法判读的作答标记为 `unknown`。
- **可选盲审：** 同时添加 `--judge-url` 和 `--judge-model` 后，对课堂是否提前给答案或关键步骤采两票；审阅输入不含教师型号、组名或对照作答。

这里只发布推理与评测源码和演示。不包含模型权重、实验题库、检查点、日志或部署队列。
