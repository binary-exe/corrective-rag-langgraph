# Demo run: Corrective RAG

LLM: `openrouter` / `nvidia/nemotron-3.5-lightning:free` | thresholds: upper 0.6, lower 0.3

## 1. Processing and indexing

- 30 Wikipedia articles -> cleaned -> 933 chunks (max 800 chars, 120 overlap)
- 933 `sentence-transformers/all-MiniLM-L6-v2` vectors in ChromaDB (cosine)

## 2. Questions

### 2.1 Why is Apache Spark usually faster than Hadoop MapReduce?

Expected route: **correct**. Actual route: **correct**

```text
Path: retrieve -> evaluate -> refine_local -> generate
Retrieved chunks, graded by llm:
  relevance 0.50 | similarity 0.70 | Apache Spark > Overview
  relevance 0.00 | similarity 0.67 | Apache Hadoop > Difference between Hadoop 1 and Hadoop 2 (YARN)
  relevance 0.00 | similarity 0.67 | Apache Hadoop > Overview
  relevance 0.20 | similarity 0.67 | Apache Spark > Introduction
  relevance 1.00 | similarity 0.66 | Apache Spark > Overview
Verdict: CORRECT
Knowledge strips kept: 7 local, 0 web
```

**Answer**

According to [1], Apache Spark is dramatically faster than Hadoop MapReduce because MapReduce forces a linear dataflow that requires programs to "read input data from disk, map a function across the data, reduce the results of the map, and store reduction results on disk" at every step, incurring heavy disk I/O. Spark reduces latency "by several orders of magnitude" by managing the workflow as a directed acyclic graph (DAG) where nodes represent RDDs and edges represent operations, and by providing RDDs as a working set that offers a restricted form of distributed shared memory, enabling iterative algorithms and interactive data analysis without repeated disk writes.

Sources:

- [1] (local) Apache Spark: https://en.wikipedia.org/wiki/Apache_Spark

### 2.2 How does Apache Flink compare with Apache Spark for stream processing?

Expected route: **ambiguous**. Actual route: **ambiguous**

```text
Path: retrieve -> evaluate -> refine_local -> rewrite_query -> web_search -> generate
Retrieved chunks, graded by llm:
  relevance 0.50 | similarity 0.73 | Apache Spark > Spark Structured Streaming
  relevance 0.20 | similarity 0.69 | Apache Spark > Spark Structured Streaming
  relevance 0.20 | similarity 0.63 | Apache Spark > Introduction
  relevance 0.20 | similarity 0.59 | Apache Spark > Spark Declarative Pipelines
  relevance 0.20 | similarity 0.59 | Apache Spark > Overview
Verdict: AMBIGUOUS
Web search query: Apache Flink stream processing
Web articles: Apache Flink, Apache Samza
Knowledge strips kept: 6 local, 8 web
```

**Answer**

- Spark structures streaming as micro‑batches, incurring latency equal to the mini‑batch duration and using RDD transformations on those batches [1]. The same application code can serve both batch and streaming use cases, supporting lambda architecture [1].  
- Flink provides a high‑throughput, low‑latency streaming engine that processes events directly, with built‑in support for event‑time processing and state management [2]. Programs use a DataStream API for unbounded streams and are automatically compiled into dataflow programs executable in cluster or cloud environments, supporting Java, Python, and SQL [2].  
- Comparison: Spark’s streaming convenience trades latency for unified batch/stream code, while Flink targets lower latency and event‑by‑event processing with a dedicated streaming API [1][2].

Sources:

- [1] (local) Apache Spark: https://en.wikipedia.org/wiki/Apache_Spark
- [2] (web) Apache Flink: https://en.wikipedia.org/wiki/Apache_Flink

### 2.3 What is XGBoost and why is it popular in machine learning competitions?

Expected route: **incorrect**. Actual route: **incorrect**

```text
Path: retrieve -> evaluate -> rewrite_query -> web_search -> generate
Retrieved chunks, graded by llm:
  relevance 0.00 | similarity 0.41 | Scikit-learn > Overview
  relevance 0.00 | similarity 0.41 | Scikit-learn > Applications
  relevance 0.00 | similarity 0.41 | Scikit-learn > Finance and Insurance
  relevance 0.00 | similarity 0.40 | Scikit-learn > Technology
  relevance 0.00 | similarity 0.39 | Scikit-learn > Awards
Verdict: INCORRECT
Web search query: XGBoost machine learning competitions
Web articles: XGBoost, Machine learning
Knowledge strips kept: 0 local, 8 web
```

**Answer**

- XGBoost is an open-source software library that provides a regularizing gradient boosting framework, supporting multiple programming languages including C++, Java, Python, R, Julia, Perl, and Scala [1].  
- It gained widespread popularity in the mid‑2010s and became the algorithm of choice for many winning teams in machine learning competitions [1].  
- Its popularity in competition circles was solidified after being used in the winning solution of the Higgs Machine Learning Challenge, and it has since been widely adopted in the Kaggle community for a large number of competitions [1].  
- XGBoost differs from standard gradient boosting by working as Newton–Raphson in function space, using a second‑order Taylor approximation in the loss function to make the connection to the Newton–Raphson method [1].

Sources:

- [1] (web) XGBoost: https://en.wikipedia.org/wiki/XGBoost

