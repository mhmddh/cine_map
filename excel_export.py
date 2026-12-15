"""Write the scraped data to one Excel file with three sheets: Cinemas, Movies, Showtimes."""
from datetime import datetime

import pandas as pd


def export_excel(cinemas, movies, showtimes, path):
    path.parent.mkdir(parents=True, exist_ok=True)

    cinemas_df = pd.DataFrame(cinemas, columns=["_id", "name", "address", "city", "postal_code"])
    cinemas_df.columns = ["Cinema ID", "Name", "Address", "City", "Postal Code"]
    cinemas_df = cinemas_df.sort_values(["Postal Code", "Name"])

    movies_df = pd.DataFrame(
        movies, columns=["_id", "title", "original_title", "duration_minutes", "genre", "poster_url"]
    )
    movies_df.columns = ["Movie ID", "Title", "Original Title", "Duration (min)", "Genre", "Poster URL"]
    movies_df["Duration (min)"] = movies_df["Duration (min)"].astype("Int64")  # whole numbers, blank if unknown
    movies_df = movies_df.sort_values("Title", key=lambda s: s.str.lower())

    showtimes_df = pd.DataFrame(showtimes, columns=[
        "cinema_id", "cinema_name", "movie_id", "movie_title", "date", "time",
        "language", "format", "room", "booking_url",
    ])
    showtimes_df = showtimes_df.sort_values(["date", "time", "cinema_name", "movie_title"])
    # real Excel dates instead of text (times are converted in format_sheet: pandas writes them as text)
    showtimes_df["date"] = showtimes_df["date"].map(lambda d: datetime.strptime(d, "%Y-%m-%d").date())
    showtimes_df.columns = [
        "Cinema ID", "Cinema Name", "Movie ID", "Movie Title", "Date", "Time",
        "Language", "Format", "Room", "Booking URL",
    ]

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in [("Cinemas", cinemas_df), ("Movies", movies_df), ("Showtimes", showtimes_df)]:
            df.to_excel(writer, sheet_name=name, index=False)
            format_sheet(writer.sheets[name])


def format_sheet(sheet):
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.iter_cols(min_row=1):
        header = column[0].value
        for cell in column[1:]:
            if header == "Date":
                cell.number_format = "DD/MM/YYYY"
            elif header == "Time":
                if isinstance(cell.value, str):
                    cell.value = datetime.strptime(cell.value, "%H:%M").time()
                cell.number_format = "HH:MM"
            elif header.endswith("URL") and cell.value:
                cell.hyperlink = cell.value  # clickable link
                cell.style = "Hyperlink"
        # column width from the longest value (capped)
        longest = max(len(str(cell.value)) for cell in column[:500] if cell.value is not None)
        width = {"Date": 12, "Time": 8}.get(header, min(longest + 2, 60))
        sheet.column_dimensions[column[0].column_letter].width = width
