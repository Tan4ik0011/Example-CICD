FROM docker.elastic.co/logstash/logstash:8.19.0
RUN bin/logstash-plugin install --version 2.1.1 logstash-output-opensearch
COPY pipelines.yml nginx-template.json /usr/share/logstash/config/
COPY pipeline.conf /usr/share/logstash/pipeline/logstash.conf
COPY nginx.conf /usr/share/logstash/pipeline/nginx.conf
