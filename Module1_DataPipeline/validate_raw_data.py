from pathlib import Path

import duckdb


# ============================================================
# CẤU HÌNH CHO BỘ DỮ LIỆU ĐANG KIỂM TRA
# ============================================================

project_dir = Path(__file__).resolve().parent
db_path = project_dir / "data/nyc_taxi.duckdb"
source_path = project_dir / "data/raw/green_tripdata_2026-01.parquet"

if not db_path.is_file():
    raise FileNotFoundError(f"FAIL: không tìm thấy database: {db_path}")


with duckdb.connect(str(db_path), read_only=True) as connection:
    # ========================================================
    # TOPIC 1: NON-EMPTY LOADS AND EXPECTED ROW COUNTS
    # ========================================================

    # 1.1. Bảng phải có dữ liệu.
    total_rows = connection.execute("""
        SELECT COUNT(*)
        FROM green_trips_2026_01
    """).fetchone()[0]

    if total_rows == 0:
        raise ValueError("FAIL: green_trips_2026_01 không có dữ liệu.")

    print(f"PASS: bảng có {total_rows:,} dòng.")

    # 1.2. Số dòng bảng phải khớp file nguồn của tháng.
    # Quy tắc này phù hợp vì ingestion chưa lọc hoặc loại dòng nào.
    if not source_path.is_file():
        raise FileNotFoundError(f"FAIL: không tìm thấy file nguồn: {source_path}")

    source_rows = connection.execute(
        "SELECT COUNT(*) FROM read_parquet(?)",
        [str(source_path)],
    ).fetchone()[0]

    if total_rows != source_rows:
        raise ValueError(
            f"FAIL: bảng có {total_rows:,} dòng, file nguồn có {source_rows:,} dòng."
        )

    print(f"PASS: số dòng khớp file nguồn — {source_rows:,} dòng.")

    # ========================================================
    # TOPIC 2: COLUMN TYPES, NULL RATES AND VALID VALUE RANGES
    # ========================================================

    # 2.1. Kiểm tra sự tồn tại và kiểu dữ liệu của các cột cần dùng.
    expected_types = {
        "lpep_pickup_datetime": "TIMESTAMP",
        "trip_distance": "DOUBLE",
        "fare_amount": "DOUBLE",
        "total_amount": "DOUBLE",
    }

    columns = connection.execute("""
        DESCRIBE green_trips_2026_01
    """).fetchall()

    actual_types = {}

    for column in columns:
        # column[0]: tên cột; column[1]: kiểu dữ liệu.
        actual_types[column[0]] = column[1]

    for column_name, expected_type in expected_types.items():
        actual_type = actual_types.get(column_name)

        if actual_type != expected_type:
            raise ValueError(
                f"FAIL: {column_name} có kiểu {actual_type}, kỳ vọng {expected_type}."
            )

        print(f"PASS: {column_name} có kiểu {actual_type}.")

    # 2.2. Đo số lượng và tỷ lệ NULL.
    null_counts = connection.execute("""
        SELECT
            COUNT(*) FILTER (
                WHERE lpep_pickup_datetime IS NULL
            ),
            COUNT(*) FILTER (
                WHERE trip_distance IS NULL
            ),
            COUNT(*) FILTER (
                WHERE fare_amount IS NULL
            ),
            COUNT(*) FILTER (
                WHERE total_amount IS NULL
            )
        FROM green_trips_2026_01
    """).fetchone()

    column_names = [
        "lpep_pickup_datetime",
        "trip_distance",
        "fare_amount",
        "total_amount",
    ]

    for column_name, null_count in zip(column_names, null_counts):
        null_rate = 100.0 * null_count / total_rows

        print(f"INFO: {column_name}: {null_count:,} NULL ({null_rate:.2f}%).")

    # Quy tắc bắt buộc của bài: thời gian đón không được thiếu.
    # Các cột còn lại hiện chỉ đo NULL, chưa đặt ngưỡng thất bại.
    if null_counts[0] > 0:
        raise ValueError(f"FAIL: có {null_counts[0]:,} dòng thiếu thời gian đón.")

    print("PASS: thời gian đón không bị NULL.")

    # 2.3. Kiểm tra khoảng cách.
    min_distance, max_distance, negative_count, extreme_count = connection.execute("""
            SELECT
                MIN(trip_distance),
                MAX(trip_distance),
                COUNT(*) FILTER (WHERE trip_distance < 0),
                COUNT(*) FILTER (WHERE trip_distance >= 100)
            FROM green_trips_2026_01
        """).fetchone()

    print(
        f"INFO: khoảng cách nhỏ nhất/lớn nhất: {min_distance} / {max_distance} miles."
    )
    print(f"INFO: số chuyến có khoảng cách âm: {negative_count:,}.")
    print(f"INFO: số chuyến từ 100 miles trở lên: {extreme_count:,}.")

    # Quy tắc bắt buộc của bài: khoảng cách không được âm.
    if negative_count > 0:
        raise ValueError("FAIL: có trip_distance âm.")

    print("PASS: không có trip_distance âm.")

    # Ngưỡng 100 miles chỉ dùng để cảnh báo, chưa kết luận dữ liệu sai.
    if extreme_count > 0:
        print("WARN: có chuyến từ 100 miles trở lên, cần xem xét.")

    # 2.4. Kiểm tra khoảng giá trị tiền cước.
    min_fare, max_fare, negative_fares = connection.execute("""
        SELECT
            MIN(fare_amount),
            MAX(fare_amount),
            COUNT(*) FILTER (WHERE fare_amount < 0)
        FROM green_trips_2026_01
    """).fetchone()

    print(f"INFO: tiền cước nhỏ nhất/lớn nhất: {min_fare} / {max_fare}.")
    print(f"INFO: số chuyến có tiền cước âm: {negative_fares:,}.")

    # Tiền âm cần xem xét nghiệp vụ, không tự động coi là lỗi.
    if negative_fares > 0:
        print("WARN: có tiền cước âm, cần kiểm tra ý nghĩa.")

    # ========================================================
    # TOPIC 3: DUPLICATES AND UNEXPECTED DATE RANGES
    # ========================================================

    # 3.1. Phát hiện các dòng giống nhau ở tất cả các cột.
    unique_rows = connection.execute("""
        SELECT COUNT(*)
        FROM (
            SELECT DISTINCT *
            FROM green_trips_2026_01
        ) AS distinct_trips
    """).fetchone()[0]

    duplicate_rows = total_rows - unique_rows

    print(f"INFO: số dòng trùng dư: {duplicate_rows:,}.")

    # Chưa có khóa định danh chuyến đi để kết luận trùng nghiệp vụ.
    if duplicate_rows > 0:
        print("WARN: có các dòng giống nhau hoàn toàn.")
    else:
        print("PASS: không có dòng trùng hoàn toàn.")

    # 3.2. Kiểm tra thời gian đón có thuộc tháng dự kiến không.
    earliest, latest, outside_month = connection.execute("""
        SELECT
            MIN(lpep_pickup_datetime),
            MAX(lpep_pickup_datetime),
            COUNT(*) FILTER (
                WHERE lpep_pickup_datetime < TIMESTAMP '2026-01-01'
                   OR lpep_pickup_datetime >= TIMESTAMP '2026-02-01'
            )
        FROM green_trips_2026_01
    """).fetchone()

    print(f"INFO: thời gian đón sớm nhất: {earliest}.")
    print(f"INFO: thời gian đón muộn nhất: {latest}.")
    print(f"INFO: số chuyến ngoài tháng dự kiến: {outside_month:,}.")

    # Quy tắc nghiêm ngặt của bài: pickup phải thuộc tháng 01/2026.
    if outside_month > 0:
        raise ValueError(f"FAIL: có {outside_month:,} chuyến ngoài tháng 01/2026.")

    print("PASS: thời gian đón nằm trong tháng 01/2026.")

    # ========================================================
    # TOPIC 4: FAILING FAST
    # ========================================================
    # Các lệnh raise phía trên thực hiện fail fast:
    # - Dừng ngay ở quy tắc bắt buộc đầu tiên bị vi phạm.
    # - Các kiểm tra phía sau không chạy.
    # - Script trả mã thoát lỗi.
    #
    # WARN chỉ cảnh báo, không làm script thất bại.
    # Script chỉ đọc và kiểm tra, không sửa hoặc xóa dữ liệu.

    print("\nPASS: tất cả kiểm tra bắt buộc đã đạt.")
