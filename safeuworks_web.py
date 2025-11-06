import streamlit as st
import pandas as pd
from datetime import datetime
import os
import sys
from fpdf import FPDF
import requests
from geopy.geocoders import Nominatim

# --------------------------------------------
# 기본 설정
# --------------------------------------------
st.set_page_config(page_title="🦺 세이프유 웍스 - 서울특별시", layout="wide")

DATA_FILE = "accident_data.csv"
if not os.path.exists(DATA_FILE):
    pd.DataFrame(columns=["날짜","지역","지역코드","사고유형","내용","사진경로","보고서"]).to_csv(DATA_FILE,index=False)

SEOUL_REGION_CODES = {
    "서울특별시 종로구": "11110","서울특별시 중구": "11140","서울특별시 용산구": "11170","서울특별시 성동구": "11200",
    "서울특별시 광진구": "11215","서울특별시 동대문구": "11230","서울특별시 중랑구": "11260","서울특별시 성북구": "11290",
    "서울특별시 강북구": "11305","서울특별시 도봉구": "11320","서울특별시 노원구": "11350","서울특별시 은평구": "11380",
    "서울특별시 서대문구": "11410","서울특별시 마포구": "11440","서울특별시 양천구": "11470","서울특별시 강서구": "11500",
    "서울특별시 구로구": "11530","서울특별시 금천구": "11545","서울특별시 영등포구": "11560","서울특별시 동작구": "11590",
    "서울특별시 관악구": "11620","서울특별시 서초구": "11650","서울특별시 강남구": "11680","서울특별시 송파구": "11710",
    "서울특별시 강동구": "11740"
}

# --------------------------------------------
# 한글 폰트 자동 탐색
# --------------------------------------------
def find_korean_font():
    candidates = []
    local_fonts = [
        os.path.join("fonts", "NanumGothic.ttf"),
        os.path.join("fonts", "NotoSansKR-Regular.ttf"),
        os.path.join("fonts", "MalgunGothic.ttf"),
    ]
    candidates += local_fonts
    if sys.platform.startswith("win"):
        candidates += [r"C:\Windows\Fonts\malgun.ttf"]
    elif sys.platform == "darwin":
        candidates += ["/System/Library/Fonts/AppleSDGothicNeo.ttc"]
    else:
        candidates += ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for p in candidates:
        if os.path.exists(p):
            return p
    return ""

FONT_PATH = find_korean_font()

# --------------------------------------------
# PDF 생성
# --------------------------------------------
def make_pdf(date, region, region_code, accident_type, description, photo_path=None):
    pdf_dir = "reports"
    os.makedirs(pdf_dir, exist_ok=True)
    pdf_path = os.path.join(pdf_dir, f"{date.strftime('%Y%m%d')}_{region}_사고보고서.pdf")

    pdf = FPDF()
    pdf.add_page()
    if FONT_PATH:
        try:
            pdf.add_font("KR", "", FONT_PATH, uni=True)
            pdf.set_font("KR", "", 16)
        except:
            pdf.set_font("Arial", "", 16)
    else:
        pdf.set_font("Arial", "", 16)

    pdf.cell(200, 10, txt="사고 보고서 (SafeU Works)", ln=True, align="C")
    if FONT_PATH:
        pdf.set_font("KR", "", 12)
    else:
        pdf.set_font("Arial", "", 12)

    pdf.cell(200, 10, txt=f"날짜: {date.strftime('%Y-%m-%d')}", ln=True)
    pdf.cell(200, 10, txt=f"지역: {region} ({region_code})", ln=True)
    pdf.cell(200, 10, txt=f"사고유형: {accident_type}", ln=True)
    pdf.multi_cell(0, 10, txt=f"사고 내용:\n{description}")

    if photo_path:
        try:
            pdf.image(photo_path, x=30, y=90, w=150)
        except Exception as e:
            pdf.cell(200, 10, txt=f"⚠️ 이미지 추가 실패: {e}", ln=True)
    pdf.output(pdf_path)
    return pdf_path

# --------------------------------------------
# 실시간 기후 정보 + 적합성 평가
# --------------------------------------------
def get_weather_by_region(region_name):
    geolocator = Nominatim(user_agent="safeuworks")
    try:
        location = geolocator.geocode(region_name)
        if not location:
            return {"error": "지역을 찾을 수 없습니다."}

        lat, lon = location.latitude, location.longitude
        url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
               "&current_weather=true"
               "&hourly=relative_humidity_2m,rain,snowfall"
               "&timezone=auto")
        res = requests.get(url, timeout=10)
        res.raise_for_status()
        j = res.json()
        weather = j.get("current_weather", {})
        hourly = j.get("hourly", {})
        if hourly:
            last_idx = len(hourly.get("time", [])) - 1
            weather["relative_humidity"] = hourly.get("relative_humidity_2m", [None])[last_idx]
            weather["rain"] = hourly.get("rain", [None])[last_idx]
            weather["snowfall"] = hourly.get("snowfall", [None])[last_idx]
        weather["lat"] = lat
        weather["lon"] = lon
        return weather
    except Exception as e:
        return {"error": str(e)}

# --------------------------------------------
# 기후 등급 평가 함수
# --------------------------------------------
def evaluate_weather(weather):
    temp = weather.get("temperature", 0)
    humidity = weather.get("relative_humidity", 0)
    rain = weather.get("rain", 0)
    snow = weather.get("snowfall", 0)
    wind = weather.get("windspeed", 0)

    grade = "적합"
    reasons = []

    # 기온 평가
    if temp <= -5 or temp >= 35:
        grade = "위험"
        reasons.append("기온이 극단적입니다 (한파·폭염).")
    elif temp < 0 or temp > 30:
        grade = "주의"
        reasons.append("기온이 다소 부적합합니다 (저온·고온).")

    # 습도 평가
    if humidity and humidity > 85:
        if grade != "위험":
            grade = "주의"
        reasons.append("습도가 높아 콘크리트 양생 및 미끄럼 위험이 있습니다.")

    # 강우량 평가
    if rain and rain >= 2:
        grade = "위험"
        reasons.append(f"강우량이 {rain}mm로 많아 실외 작업이 부적합합니다.")

    # 강설량 평가
    if snow and snow >= 0.5:
        if grade != "위험":
            grade = "주의"
        reasons.append(f"강설량이 {snow}cm로 시야 및 작업 안정성 저하 우려가 있습니다.")

    # 풍속 평가
    if wind >= 10:
        if grade != "위험":
            grade = "주의"
        reasons.append(f"풍속이 {wind}m/s로 높아 고소작업에 주의가 필요합니다.")

    # 최종 등급 색상 + 사유
    if grade == "위험":
        display = "🔴 위험"
    elif grade == "주의":
        display = "🟠 주의"
    else:
        display = "🟢 적합"
        reasons.append("기상조건 양호 (모든 항목 정상 범위).")

    return display, reasons

# --------------------------------------------
# UI 구성
# --------------------------------------------
st.title("🦺 세이프유 웍스 - 서울특별시 안전관리 자동화 시스템")

tab1, tab2, tab3, tab4 = st.tabs(["📋 사고기록","📊 사고현황","🛠 작업환경","⚙️ 설정"])

# -----------------------
# ① 사고기록
# -----------------------
with tab1:
    st.subheader("사고기록 등록")
    date = st.date_input("사고 날짜", datetime.now())
    region = st.text_input("지역 (예: 서울특별시 강남구)")
    region_code = SEOUL_REGION_CODES.get(region, "미등록 지역")

    if region_code != "미등록 지역":
        st.success(f"자동검색된 지역코드: {region_code}")
    else:
        st.warning("⚠️ 서울특별시 내 지역명을 정확히 입력해주세요.")
        region_code = st.text_input("직접 지역코드 입력", "")

    accident_type = st.selectbox("사고 유형", ["추락","낙하","전도","끼임","감전","기타"])
    description = st.text_area("사고 내용")
    photo = st.file_uploader("사고 현장 사진 업로드", type=["jpg","jpeg","png"])

    if st.button("기록 저장 및 보고서 자동생성"):
        if not description or not region:
            st.error("❌ 지역명과 사고 내용을 입력해주세요.")
        else:
            os.makedirs("photos", exist_ok=True)
            photo_path = None
            if photo:
                photo_path = os.path.join("photos", photo.name)
                with open(photo_path, "wb") as f:
                    f.write(photo.getbuffer())
            pdf_path = make_pdf(date, region, region_code, accident_type, description, photo_path)

            df = pd.read_csv(DATA_FILE)
            new_row = {
                "날짜": date.strftime("%Y-%m-%d"),
                "지역": region,
                "지역코드": region_code,
                "사고유형": accident_type,
                "내용": description,
                "사진경로": photo_path,
                "보고서": pdf_path
            }
            df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
            df.to_csv(DATA_FILE, index=False)

            st.success("✅ 사고기록이 저장되고 보고서가 자동 생성되었습니다.")
            with open(pdf_path, "rb") as f:
                st.download_button("📄 보고서 다운로드", f, file_name=os.path.basename(pdf_path))

# -----------------------
# ② 사고현황
# -----------------------
with tab2:
    st.subheader("사고현황 통계")
    df = pd.read_csv(DATA_FILE)
    if len(df) == 0:
        st.warning("등록된 사고 데이터가 없습니다.")
    else:
        st.dataframe(df)
        chart_data = df["사고유형"].value_counts(normalize=True) * 100
        st.bar_chart(chart_data)
        st.write("사고유형별 비율(%)")
        st.dataframe(chart_data.round(2))

# --------------------------------------------
# 작업환경 탭 (기후데이터 + 등급판정 + 이유)
# --------------------------------------------
with tab3:
    st.subheader("작업환경 모니터링 🌦️ (실시간 기후 정보 및 적합성 평가)")
    region_input = st.text_input("지역명 입력 (예: 서울특별시 강남구)")

    if st.button("현재 기후 조회"):
        if not region_input:
            st.warning("지역명을 입력하세요.")
        else:
            with st.spinner("실시간 기후 데이터를 불러오는 중..."):
                weather = get_weather_by_region(region_input)

            if "error" in weather:
                st.error(f"⚠️ 오류: {weather['error']}")
            else:
                st.success(f"✅ {region_input} 실시간 기후 데이터")
                st.write(f"📍 위도: {weather['lat']:.4f}, 경도: {weather['lon']:.4f}")
                st.metric("🌡 현재기온 (°C)", f"{weather.get('temperature')} °C")
                st.metric("🌬 풍속 (m/s)", f"{weather.get('windspeed')} m/s")
                st.metric("💧 습도 (%)", f"{weather.get('relative_humidity')} %")
                st.metric("☔ 최근 강우량 (mm)", f"{weather.get('rain')} mm")
                st.metric("❄️ 최근 강설량 (cm)", f"{weather.get('snowfall')} cm")
                st.write(f"⏰ 관측 시각: {weather.get('time')}")

                # 자동 기후 등급 평가
                grade, reasons = evaluate_weather(weather)
                st.markdown("---")
                st.markdown(f"### ⚙️ 건설환경 기후등급: {grade}")

                # 등급에 따른 색상 표시
                if "위험" in grade:
                    st.error("🚨 작업 중지 권장: " + " / ".join(reasons))
                elif "주의" in grade:
                    st.warning("⚠️ 주의 필요: " + " / ".join(reasons))
                else:
                    st.success("✅ 안전: " + " / ".join(reasons))

# -----------------------
# ④ 설정
# -----------------------
with tab4:
    st.subheader("데이터 초기화")
    if st.button("데이터 전체 초기화"):
        pd.DataFrame(columns=["날짜","지역","지역코드","사고유형","내용","사진경로","보고서"]).to_csv(DATA_FILE,index=False)
        st.success("✅ 데이터가 초기화되었습니다.")
