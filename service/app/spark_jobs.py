import os
import socket

from pyspark.sql import SparkSession


def run_sample_job():
    spark = (
        SparkSession.builder
        .master(os.getenv("SPARK_MASTER", "spark://spark-master:7077"))
        .appName("Project4SparkJob")
        .config("spark.driver.host", socket.gethostbyname(socket.gethostname()))
        .config("spark.cores.max", "1")
        .config("spark.executor.memory", "512m")
        .getOrCreate()
    )

    try:
        return spark.range(10).count()
    finally:
        spark.stop()