import asyncio
import os
import ssl

import pytest
import redis
from redis.asyncio.connection import SSLConnection

import onyx.redis.redis_pool as redis_pool_module
from onyx.redis.redis_pool import get_async_redis_connection
from onyx.redis.redis_pool import RedisPool
from onyx.utils.logger import setup_logger

logger = setup_logger()


def test_async_redis_ssl_cert_reqs_none_disables_verification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The async Redis client must honor REDIS_SSL_CERT_REQS.

    Heroku Redis serves a self-signed cert chain. With REDIS_SSL_CERT_REQS="none"
    the async client must NOT verify the cert (CERT_NONE); otherwise every
    auth-token lookup raises CERTIFICATE_VERIFY_FAILED and tenant resolution in
    the request middleware fails, taking down all authenticated routes.

    Regression test for passing an SSLContext into redis-py's bool `ssl=` param,
    which silently fell back to redis-py's default ssl_cert_reqs="required".
    """
    monkeypatch.setattr(redis_pool_module, "_async_redis_connection", None)
    monkeypatch.setattr(redis_pool_module, "_async_lock", asyncio.Lock())
    monkeypatch.setattr(redis_pool_module, "USE_REDIS_IAM_AUTH", False)
    monkeypatch.setattr(redis_pool_module, "REDIS_SSL", True)
    monkeypatch.setattr(redis_pool_module, "REDIS_SSL_CERT_REQS", "none")
    monkeypatch.setattr(redis_pool_module, "REDIS_SSL_CA_CERTS", None)
    monkeypatch.setattr(redis_pool_module, "REDIS_HOST", "localhost")
    monkeypatch.setattr(redis_pool_module, "REDIS_PORT", 6379)

    try:
        conn = asyncio.run(get_async_redis_connection())
        pool = conn.connection_pool
        assert pool.connection_class is SSLConnection
        raw = pool.make_connection()
        assert isinstance(raw, SSLConnection)
        assert raw.cert_reqs == ssl.CERT_NONE
        assert raw.check_hostname is False
    finally:
        monkeypatch.setattr(redis_pool_module, "_async_redis_connection", None)


@pytest.mark.skipif(
    os.getenv("REDIS_CLOUD_PYTEST_PASSWORD", "") == "",
    reason="Environment variable REDIS_CLOUD_PYTEST_PASSWORD is not set",
)
def test_redis_ssl() -> None:
    REDIS_PASSWORD = os.environ.get("REDIS_CLOUD_PYTEST_PASSWORD")
    REDIS_HOST = "redis-15414.c267.us-east-1-4.ec2.redns.redis-cloud.com"
    REDIS_PORT = 15414
    REDIS_SSL_CERT_REQS = "required"

    assert REDIS_PASSWORD

    # Construct the path to the CA certificate for the redis ssl test instance
    # it contains no secret data, so it's OK to have checked in!
    current_dir = os.path.dirname(__file__)
    REDIS_SSL_CA_CERTS = os.path.join(current_dir, "redis_ca.pem")

    pool = RedisPool.create_pool(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD,
        ssl=True,
        ssl_cert_reqs=REDIS_SSL_CERT_REQS,
        ssl_ca_certs=REDIS_SSL_CA_CERTS,
    )

    r = redis.Redis(connection_pool=pool)
    assert r.ping()
