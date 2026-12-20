import unittest
from build_restaurants import addrkey, region, merchant_address, build, valid_coord
class TestRegions(unittest.TestCase):
    def test_address(self):
        self.assertEqual(addrkey("경기도 부천시 원미구 부천로 123-4"),addrkey("경기 부천시 원미구 부천로 123-4, 1층"))
        self.assertNotEqual(addrkey("경기도 부천시 원미구 부천로 123-4"),addrkey("경기도 부천시 원미구 부천로 123-5"))
        self.assertNotEqual(addrkey("경기도 광주시 중앙로 1"),addrkey("경기도 광명시 중앙로 1"))
        self.assertNotEqual(addrkey("경기도 양평군 양평읍 공흥리 1"),addrkey("경기도 양평군 양서면 공흥리 1"))
        self.assertEqual(merchant_address("부천시 원미구 부천로 1","경기","부천시"),"경기 부천시 원미구 부천로 1")
        self.assertEqual(region("경기도 가평군 가평읍 중앙로 1"),("경기","가평군"))
        self.assertEqual(region("서울특별시 구로구 경인로 1"),("서울","구로구"))
        self.assertEqual(region("인천광역시 부평구 경인로 1"),("인천","부평구"))
        self.assertIsNone(region("부산광역시 중구 중앙로 1"))
    def test_build(self):
        shops=[{"시도명":"경기도","상호명":"검증식당","도로명주소":"경기도 부천시 원미구 부천로 1","위도":"37.5","경도":"126.78","상권업종대분류명":"음식","상권업종소분류명":"백반/한정식"}]
        merchants=[{"시도":"경기","시군구":"부천시","가맹점명":"검증식당","주소":"경기 부천시 원미구 부천로 1","디지털형 가맹 여부":"Y","지류형 가맹 여부":"N"}]
        a,b=build(merchants,shops)
        self.assertEqual(len(a),1);self.assertTrue(a[0]["digital"]);self.assertFalse(a[0]["paper"])
        merchants[0]["주소"]="경기도 부천시 원미구 부천로 2"
        self.assertEqual(len(build(merchants,shops)[0]),0)
    def test_incheon_reform(self):
        base={"시도명":"인천광역시","상호명":"검증식당","도로명주소":"인천광역시 제물포구 중앙로 123-4","위도":"37.48","경도":"126.62","상권업종대분류명":"음식","상권업종소분류명":"백반/한정식"}
        m={"시도":"인천","시군구":"중구","가맹점명":"검증식당","주소":"인천 중구 중앙로 123-4","디지털형 가맹 여부":"Y","지류형 가맹 여부":"N"}
        self.assertEqual(len(build([m],[base])[0]),1)
        duplicate=dict(base,도로명주소="인천광역시 영종구 중앙로 123-4",경도="126.51")
        self.assertEqual(len(build([m],[base,duplicate])[0]),0)
        m["주소"]="인천 중구 중앙로 123-5"
        self.assertEqual(len(build([m],[base])[0]),0)
        self.assertTrue(valid_coord(region("인천광역시 옹진군 백령면 백령로 1"),37.96,124.68))
if __name__=="__main__": unittest.main()
