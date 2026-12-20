#!/usr/bin/env python3
"""Build Seoul, Gyeonggi and Incheon Onnuri restaurant JSON from official CSV exports (no API key).
Usage: python build_restaurants.py merchants.csv shops.zip --out restaurants.json
Existing data is preserved unless --replace is specified. Unmatched merchants are
reported separately; no guessed coordinates are generated.
"""
import argparse, csv, io, json, re, unicodedata, zipfile
from pathlib import Path
from collections import defaultdict

MERCHANT_SOURCE = "https://www.data.go.kr/data/3060079/fileData.do"
SHOP_SOURCE = "https://www.data.go.kr/data/15083033/fileData.do"

def decode_csv(raw):
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return csv.DictReader(io.StringIO(raw.decode(enc)))
        except UnicodeDecodeError:
            continue
    raise ValueError("지원하지 않는 CSV 인코딩")

def read_csv(path, shops=False):
    p = Path(path)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            candidates = [n for n in z.namelist() if n.lower().endswith(".csv") and not n.startswith("__MACOSX/")]
            if shops:
                selected = []
                for aliases in (("서울", "seoul"), ("경기", "gyeonggi"), ("인천", "incheon")):
                    matches = [n for n in candidates if any(a in Path(n).name.lower() for a in aliases)]
                    if len(matches) == 1: selected.extend(matches)
                if len(selected) == 3:
                    candidates = selected
                elif len(candidates) != 1:
                    raise ValueError("서울·경기·인천 상가 CSV를 각각 식별할 수 없습니다: "+str(candidates))
            elif len(candidates) != 1:
                raise ValueError("가맹점 CSV가 하나가 아닙니다")
            for n in candidates:
                print("Loading",n)
                yield from decode_csv(z.read(n))
    else:
        yield from decode_csv(p.read_bytes())


def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", str(s or "")).lower())
def value(row, *names):
    data = {norm(k): str(v or "").strip() for k,v in row.items()}
    return next((data[norm(n)] for n in names if data.get(norm(n))), "")
SEOUL = set("종로구 중구 용산구 성동구 광진구 동대문구 중랑구 성북구 강북구 도봉구 노원구 은평구 서대문구 마포구 양천구 강서구 구로구 금천구 영등포구 동작구 관악구 서초구 강남구 송파구 강동구".split())
GYEONGGI = set("수원시 성남시 의정부시 안양시 부천시 광명시 평택시 동두천시 안산시 고양시 과천시 구리시 남양주시 오산시 시흥시 군포시 의왕시 하남시 용인시 파주시 이천시 안성시 김포시 화성시 광주시 양주시 포천시 여주시 연천군 가평군 양평군".split())

INCHEON = set("부평구 계양구 남동구 미추홀구 연수구 제물포구 영종구 서해구 검단구 강화군 옹진군".split())
INCHEON_LEGACY = {"중구","동구","서구"}
REGIONS = {"서울":SEOUL,"경기":GYEONGGI,"인천":INCHEON|INCHEON_LEGACY}
# Only historically related district pairs. Never infer the successor from district alone.
REFORM = {"중구":{"제물포구","영종구"},"동구":{"제물포구"},"서구":{"서해구","검단구"}}
def related_districts(c):
    return REFORM.get(c,set()) | {old for old,new in REFORM.items() if c in new}

def canonical(s):
    s = unicodedata.normalize("NFKC", s or "").strip()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"^서울특별시\s*", "서울 ", s)
    s = re.sub(r"^경기도\s*", "경기 ", s)
    s = re.sub(r"^인천광역시\s*", "인천 ", s)
    return re.sub(r"\s+", " ", s).strip()

def region(s):
    m = re.match(r"^(서울|경기|인천)\s+([가-힣]+(?:시|군|구))(?:\s|$)", canonical(s))
    if not m: return None
    p,c = m.groups()
    if c not in REGIONS[p]: return None
    return p,c

def addrkey(s):
    s = canonical(s)
    r = region(s)
    if not r: return ""
    # Municipality, optional district/town/village and road or lot identifier.
    # Never match across municipalities or truncate a hyphenated building number.
    m = re.match(r"^((?:서울|경기|인천)\s+[가-힣]+(?:시|군|구))\s+(.+?(?:로|길|동|가|리|읍|면))\s*(산\s*)?(\d+(?:-\d+)?)(?![\d-])(?=\s|,|$)", s)
    if not m:
        # Preserve the original Seoul matcher for previously verified records.
        if r[0]!="서울": return ""
        m0=re.search(r"(서울\s+[가-힣]+구)\s+(.+?(?:로|길|동|가))\s*(\d+(?:-\d+)?)(?!\d)",s)
        return norm(" ".join(m0.groups())) if m0 else ""
    return norm(" ".join(x for x in m.groups() if x))

def reform_keys(s):
    s=canonical(s)
    r=region(s)
    if not r or r[0]!="인천" or not related_districts(r[1]): return []
    # Only complete road address, with all sublocality text retained.
    m=re.match(r"^인천\s+[가-힣]+구\s+(.+?(?:로|길))\s*(\d+(?:-\d+)?)(?![\d-])(?=\s|,|$)",s)
    if not m: return []
    return [(r[1],norm(" ".join(m.groups())))]

def merchant_address(address, city, gu):
    s=canonical(address)
    if region(s): return s
    p=canonical(city)
    if p not in {"서울","경기","인천"}: return s
    if s.startswith(p+" "): s=s[len(p)+1:]
    # Address already starts with a municipality; do not duplicate it.
    if region(p+" "+s): return p+" "+s
    return p+" "+gu.strip()+" "+s if gu.strip() else s

def valid_coord(r, lat, lon):
    if not r: return False
    if r[0]=="서울": return 37.4<=lat<=37.75 and 126.75<=lon<=127.2
    if r[0]=="인천": return 36.8<=lat<=38.35 and 124.5<=lon<=127.0
    return 36.8<=lat<=38.35 and 126.3<=lon<=127.95

def flag(s):
    n = norm(s)
    if n in {"y","yes","true","1","가능","가맹","사용가능","취급","o","○","등록","가맹점"} or s.strip()=="○":
        return True
    if n in {"n","no","false","0","불가","미가맹","미취급","x","미등록"} or s.strip()=="×":
        return False
    return None

def restaurant(row):
    large = value(row, "상권업종대분류명")
    cat = value(row, "상권업종소분류명","업종")
    return large in {"음식","음식점","음식점업"} and not re.search(r"카페|커피|제과|베이커리|떡집|주점|술집|호프|유흥", cat)

def build(merchants, shops):
    index = defaultdict(list)
    reform_index = defaultdict(list)
    for s in shops:
        if canonical(value(s,"시도명","시도")) not in {"서울","경기","인천"} or not restaurant(s): continue
        name = value(s,"상호명","상가명")
        branch = value(s,"지점명")
        address = value(s,"도로명주소","지번주소")
        try:
            lat,lon = float(value(s,"위도")),float(value(s,"경도"))
        except ValueError: continue
        if not valid_coord(region(address),lat,lon): continue
        entry = (name,address,lat,lon,value(s,"상권업종소분류명"))
        for key in {addrkey(value(s,"도로명주소")),addrkey(value(s,"지번주소"))}-{""}:
            for n in {norm(name), norm(name+branch)}-{""}:
                index[(n,key)].append(entry)
        for district,key in reform_keys(value(s,"도로명주소")):
            for n in {norm(name),norm(name+branch)}-{""}:
                reform_index[(n,district,key)].append(entry)
    result, unmatched = [],[]
    for m in merchants:
        name = value(m,"가맹점명","상호명")
        city = value(m,"시도","시도명")
        gu = value(m,"시군구","시군구명")
        address = value(m,"주소","소재지","가맹점주소")
        address = merchant_address(address,city,gu)
        if not region(address): continue
        cat = value(m,"업종","취급품목")
        digital = flag(value(m,"디지털형 가맹 여부","디지털형 가맹여부","디지털","디지털상품권"))
        paper = flag(value(m,"지류형 가맹 여부","지류형 가맹여부","지류","지류상품권"))
        if digital is not True and paper is not True:
            unmatched.append({"name":name,"address":address,"reason":"결제 유형 미확인"}); continue
        matches = set(index.get((norm(name),addrkey(address)),[]))
        if not matches:
            for district,key in reform_keys(address):
                for other in related_districts(district):
                    matches.update(reform_index.get((norm(name),other,key),[]))
        if len(matches)!=1:
            unmatched.append({"name":name,"address":address,"reason":"상호·주소 불일치 또는 중복"}); continue
        _,actual,lat,lon,category = next(iter(matches))
        result.append(dict(name=name,address=actual,category=category or cat,lat=lat,lon=lon,digital=digital,paper=paper,source=MERCHANT_SOURCE,coordinateSource=SHOP_SOURCE,coordinateType="shop"))
    return result,unmatched

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("merchants");p.add_argument("shops")
    p.add_argument("--out",default=str(Path(__file__).with_name("restaurants.json")))
    p.add_argument("--replace",action="store_true")
    args=p.parse_args()
    records,unmatched=build(read_csv(args.merchants),read_csv(args.shops,shops=True))
    out=Path(args.out)
    if not records:
        raise SystemExit("일치 항목 0개: 기존 파일을 변경하지 않았습니다. CSV 헤더와 결제 구분을 확인하세요.")
    old=json.loads(out.read_text(encoding="utf-8")) if out.exists() and not args.replace else []
    combined={(norm(r["name"]),addrkey(r["address"]) or norm(r["address"])):r for r in old+records}
    out.write_text(json.dumps(list(combined.values()),ensure_ascii=False,indent=2),encoding="utf-8")
    out.with_suffix(".unmatched.json").write_text(json.dumps(unmatched,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"일치 {len(records)}행 / 최종 {len(combined)}곳 / 보류 {len(unmatched)}행")
if __name__=="__main__": main()
