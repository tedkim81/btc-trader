"""
upbit_client.py — 업비트 REST API 클라이언트

Public  (인증 불필요): 시세, 캔들, 오더북
Private (JWT 인증):    잔고 조회, 주문 생성/취소
"""

import uuid
import hashlib
import time
from urllib.parse import urlencode

import requests
import jwt

import config
from logger import get_logger

log = get_logger("upbit")


class UpbitClient:
    BASE = config.UPBIT_API_BASE

    def __init__(self):
        self.access_key = config.UPBIT_ACCESS_KEY
        self.secret_key = config.UPBIT_SECRET_KEY

    # ─────────────────────────────────────────
    # 인증 헤더 생성
    # ─────────────────────────────────────────
    def _auth_header(self, query_params: dict = None) -> dict:
        payload = {
            "access_key": self.access_key,
            "nonce": str(uuid.uuid4()),
        }

        if query_params:
            query_string = urlencode(query_params).encode()
            m = hashlib.sha512()
            m.update(query_string)
            payload["query_hash"] = m.hexdigest()
            payload["query_hash_alg"] = "SHA512"

        token = jwt.encode(payload, self.secret_key, algorithm="HS256")
        return {"Authorization": f"Bearer {token}"}

    # ─────────────────────────────────────────
    # 공통 요청 핸들러
    # ─────────────────────────────────────────
    def _get(self, path: str, params: dict = None, auth: bool = False) -> dict | list:
        url = f"{self.BASE}{path}"
        headers = self._auth_header(params) if auth else {}
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=10)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            log.error(f"GET {path} 실패: {e}")
            raise

    def _post(self, path: str, data: dict) -> dict:
        url = f"{self.BASE}{path}"
        headers = self._auth_header(data)
        try:
            resp = requests.post(url, json=data, headers=headers, timeout=10)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            log.error(f"POST {path} 실패: {e}")
            raise

    def _delete(self, path: str, params: dict) -> dict:
        url = f"{self.BASE}{path}"
        headers = self._auth_header(params)
        try:
            resp = requests.delete(url, params=params, headers=headers, timeout=10)
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            log.error(f"DELETE {path} 실패: {e}")
            raise

    # ─────────────────────────────────────────
    # Public API
    # ─────────────────────────────────────────
    def get_candles(self, market: str, unit: int, count: int = 200) -> list[dict]:
        """분봉 캔들 데이터 조회 (최대 200개)"""
        path = f"/candles/minutes/{unit}"
        return self._get(path, {"market": market, "count": count})

    def get_ticker(self, market: str) -> dict:
        """현재가 정보"""
        result = self._get("/ticker", {"markets": market})
        return result[0] if result else {}

    def get_orderbook(self, market: str) -> dict:
        """호가 정보"""
        result = self._get("/orderbook", {"markets": market})
        return result[0] if result else {}

    # ─────────────────────────────────────────
    # Private API
    # ─────────────────────────────────────────
    def get_accounts(self) -> list[dict]:
        """보유 자산 조회"""
        return self._get("/accounts", auth=True)

    def get_balance(self, currency: str = "KRW") -> float:
        """특정 화폐 잔고 조회"""
        accounts = self.get_accounts()
        for acc in accounts:
            if acc.get("currency") == currency:
                return float(acc.get("balance", 0))
        return 0.0

    def place_order(
        self,
        market: str,
        side: str,          # "bid" (매수) | "ask" (매도)
        volume: float = None,
        price: float = None,
        ord_type: str = "limit"  # "limit" | "price" (시장가 매수) | "market" (시장가 매도)
    ) -> dict:
        """
        주문 생성
        - 시장가 매수: side=bid, ord_type=price, price=금액(KRW)
        - 시장가 매도: side=ask, ord_type=market, volume=수량(BTC)
        - 지정가:      side=bid/ask, ord_type=limit, volume=수량, price=가격
        """
        data = {
            "market": market,
            "side": side,
            "ord_type": ord_type,
        }
        if volume is not None:
            data["volume"] = str(volume)
        if price is not None:
            data["price"] = str(price)

        log.info(f"주문 요청: {data}")
        return self._post("/orders", data)

    def cancel_order(self, uuid_str: str) -> dict:
        """주문 취소"""
        return self._delete("/order", {"uuid": uuid_str})

    def get_order(self, uuid_str: str) -> dict:
        """주문 상태 조회"""
        return self._get("/order", {"uuid": uuid_str}, auth=True)

    def get_open_orders(self, market: str) -> list[dict]:
        """미체결 주문 목록"""
        return self._get("/orders", {"market": market, "state": "wait"}, auth=True)
