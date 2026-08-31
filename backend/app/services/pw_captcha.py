"""PandaWiki share 接口 captcha（go-cap 工作量证明）求解器。

算法（与 github.com/ackcoder/go-cap v1.1.3 对齐）：
- challenge = {c: 挑战数, s: 盐长, d: 目标前缀长}
- 对每个 i (1..c)：seed = token + str(i) + 'd'
  target = prng(seed, d)   （xorshift32 伪随机串）
  salt   = prng(seed[:-1], s)
  求解 x 使 sha256(salt + str(x)) 以 target 开头
"""
import hashlib
import json
import ssl
import urllib.request


def _fnv1a(data: bytes) -> int:
    h = 0x811C9DC5
    for b in data:
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def _prng(seed: str, length: int) -> str:
    state = _fnv1a(seed.encode())
    out = ""
    while len(out) < length:
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        out += f"{state:08x}"
    return out[:length]


def solve_challenge(token: str, c: int, s: int, d: int, max_x: int = 100000) -> list[int]:
    """暴力求解全部 c 个挑战。"""
    solutions = []
    for i in range(1, c + 1):
        seed = f"{token}{i}d"
        target = _prng(seed, d)
        salt = _prng(seed[:-1], s)
        for x in range(max_x):
            if hashlib.sha256(f"{salt}{x}".encode()).hexdigest().startswith(target):
                solutions.append(x)
                break
        else:
            raise RuntimeError(f"挑战 {i} 求解失败（x > {max_x}）")
    return solutions


def get_valid_token(base_url: str, kb_id: str, ctx: ssl.SSLContext) -> str:
    """完整流程：获取挑战 → 求解 → 兑换验证 token。"""
    def post(path: str, body: dict) -> dict:
        req = urllib.request.Request(
            f"{base_url}{path}",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-KB-ID": kb_id},
            method="POST",
        )
        return json.loads(urllib.request.urlopen(req, context=ctx, timeout=30).read())

    ch = post("/share/v1/captcha/challenge", {})
    token = ch["token"]
    c, s, d = ch["challenge"]["c"], ch["challenge"]["s"], ch["challenge"]["d"]
    solutions = solve_challenge(token, c, s, d)
    result = post("/share/v1/captcha/redeem", {"token": token, "solutions": solutions})
    if result.get("success") is not True:
        raise RuntimeError(f"captcha 兑换失败: {result}")
    # VerificationResult 内嵌 *TokenData（内联序列化），token 在顶层
    return result["token"]
