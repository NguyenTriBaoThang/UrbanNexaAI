import unicodedata

import pytest

from app.services.assistant.brief import named_areas


@pytest.mark.parametrize("message, visit, avoid", [
    ("cho t lịch đi chơi trọn ngày ở thủ đức", ["thuduc"], []),
    ("cho t lich di choi tron ngay o thu duc", ["thuduc"], []),
    (unicodedata.normalize("NFD", "Đi Thủ Đức chơi"), ["thuduc"], []),
    ("mai đi quận 7", ["q7"], []), ("mai đi q7", ["q7"], []), ("mai đi Q.7, tối về", ["q7"], []), ("a day in District 7", ["q7"], []), ("di quan 7 choi", ["q7"], []),
    ("ăn tối phú mỹ hưng", ["q7"], []), ("ăn ở quận 5", ["cholon"], []), ("ăn ở chợ lớn", ["cholon"], []), ("an o khu cho lon", ["cholon"], []),
    ("cà phê quận 2", ["thaodien", "thuthiem"], []), ("cà phê quận 9", ["thuduc"], []), ("đi Gò Vấp rồi qua Bình Thạnh", ["govap", "binhthanh"], []),
    ("chơi ở quận 12", ["q12"], []), ("chơi ở q10", ["q10"], []), ("chơi ở quận 13", [], []),  # not Quận 1
    # words that only look like an area
    ("tìm quán 4 người ngồi", [], []), ("tim quan 4 nguoi ngoi", [], []), ("mở quán 7h", [], []), ("quan 5 sao", [], []),
    ("cứ chỉ mình chỗ nào vui", [], []), ("cu chi minh cho nao vui", [], []), ("mai di cu chi", ["cuchi"], []), ("tim cho lon cho 10 nguoi", [], []),
    ("mình cần giờ mở cửa của quán", [], []), ("mai đi cần giờ", ["cangio"], []), ("tim nha be be cho ca nhom", [], []),
    # areas they turn down
    ("không đi quận 1", [], ["q1"]), ("trừ gò vấp", [], ["govap"]), ("dau cung duoc tru go vap", [], ["govap"]), ("đừng xếp ở q7", [], ["q7"]), ("ko muốn qua thủ đức", [], ["thuduc"]), ("anywhere, not district 1", [], ["q1"]),
    ("không đi quận 1, quận 3 với gò vấp", [], ["q1", "q3", "govap"]), ("không đi quận 1 mà đi quận 3", ["q3"], ["q1"]), ("đi quận 3 chứ đừng đi quận 1", ["q3"], ["q1"]),
    ("bỏ quận 1, qua quận 3", ["q3"], ["q1"]), ("đổi qua quận 3", ["q3"], []),
    # a refusal of something else
    ("không nhậu, đi quận 1", ["q1"], []), ("cà phê không ồn ở thủ đức", ["thuduc"], []), ("không biết ở thủ đức có gì chơi", ["thuduc"], []),
    ("quán có không gian rộng ở quận 3", ["q3"], []), ("ăn no ở quận 5", ["cholon"], []), ("ăn dưới 100 k ở quận 5", ["cholon"], []),
    # where they set out from
    ("nhà mình ở gò vấp", [], []), ("nhà gò vấp, đi đâu gần gần", [], []), ("nha minh o go vap, mai di choi", [], []), ("mình ở q7 muốn qua quận 1 chơi", ["q1"], []), ("tụi mình đang ở bình thạnh, muốn đi thủ đức", ["thuduc"], []),
    ("đi từ gò vấp qua quận 5 ăn", ["cholon"], []), ("I live in district 7, take me to district 1", ["q1"], []), ("khách sạn của mình ở quận 1", [], []),
    # not where they set out from
    ("lên lịch cho mình ở quận 3", ["q3"], []), ("lịch cho cả nhà mình ở quận 3", ["q3"], []), ("lịch cho cả nhà quận 3", ["q3"], []), ("cà phê gần nhà mình ở gò vấp", ["govap"], []),
    ("cả nhà đi chơi ở quận 1", ["q1"], []), ("ăn tối ở quận 3", ["q3"], []), ("an toi o quan 3", ["q3"], []), ("nhà hàng ở quận 3", ["q3"], []), ("chụp ảnh ở quận 3", ["q3"], []),
    ("I want to stay in district 1 all day", ["q1"], []), ("cafes that are in district 3", ["q3"], []), ("my hotel is in district 1", [], []),
])
def test_areas_are_heard_in_the_words_of_the_visitor(message, visit, avoid):
    assert named_areas(message) == (visit, avoid)
