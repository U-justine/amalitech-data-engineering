FROM apache/airflow:2.10.5-python3.11

ARG AIRFLOW_VERSION=2.10.5
ARG PYTHON_VERSION=3.11

# Install extra Python deps against Airflow's official constraint file so they
# never upgrade/downgrade anything Airflow depends on.
COPY config/airflow/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir \
      --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt" \
      -r /tmp/requirements.txt

# Bake the DAGs into the image so the CD target doesn't need a source checkout.
# (docker-compose.yml bind-mounts ./dags over this for live editing locally.)
COPY --chown=airflow:root dags/ /opt/airflow/dags/
