from flask import Flask, render_template, request
import sqlite3
import os

app = Flask(__name__,template_folder="Templates")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database", "ipl_data.db")


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# =====================================
# 1. EXECUTIVE OVERVIEW
# =====================================

@app.route("/")
def home():
    conn = get_db_connection()

    total_deliveries = conn.execute(
        "SELECT COUNT(*) FROM deliveries"
    ).fetchone()[0]

    total_matches = conn.execute(
        "SELECT COUNT(DISTINCT match_no) FROM deliveries"
    ).fetchone()[0]

    total_teams = conn.execute("""
        SELECT COUNT(*) FROM (
            SELECT batting_team AS team FROM deliveries
            UNION
            SELECT bowling_team AS team FROM deliveries
        )
    """).fetchone()[0]

    total_players = conn.execute("""
        SELECT COUNT(*) FROM (
            SELECT striker AS player FROM deliveries
            UNION SELECT bowler FROM deliveries
            UNION SELECT player_dismissed FROM deliveries
            UNION SELECT fielder FROM deliveries
        )
        WHERE player IS NOT NULL AND TRIM(player) != ''
    """).fetchone()[0]

    team_data = conn.execute("""
        SELECT batting_team, SUM(runs_of_bat + extras) AS total_runs
        FROM deliveries
        GROUP BY batting_team
        ORDER BY total_runs DESC
    """).fetchall()

    team_labels = [row["batting_team"] for row in team_data]
    team_values = [row["total_runs"] for row in team_data]

    run_data = conn.execute("""
        SELECT striker, SUM(runs_of_bat) AS total_runs
        FROM deliveries
        GROUP BY striker
        ORDER BY total_runs DESC
        LIMIT 10
    """).fetchall()

    run_labels = [row["striker"] for row in run_data]
    run_values = [row["total_runs"] for row in run_data]

    wicket_data = conn.execute("""
        SELECT bowler, COUNT(*) AS total_wickets
        FROM deliveries
        WHERE wicket_type IS NOT NULL
        AND wicket_type != ''
        AND LOWER(wicket_type) NOT IN (
            'run out', 'retired hurt',
            'obstructing the field', 'retired out'
        )
        GROUP BY bowler
        ORDER BY total_wickets DESC
        LIMIT 10
    """).fetchall()

    wicket_labels = [row["bowler"] for row in wicket_data]
    wicket_values = [row["total_wickets"] for row in wicket_data]

    all_teams = [
        "CSK", "MI", "RCB", "KKR", "SRH",
        "DC", "PBKS", "RR", "GT", "LSG"
    ]

    performance_data = conn.execute("""
        SELECT batting_team AS team,
               SUM(runs_of_bat + extras) AS total_runs
        FROM deliveries
        GROUP BY batting_team
    """).fetchall()

    performance_dict = {
        row["team"]: row["total_runs"]
        for row in performance_data
    }

    performance_labels = all_teams
    performance_values = [
        performance_dict.get(team, 0)
        for team in all_teams
    ]

    conn.close()

    return render_template(
        "index.html",
        total_deliveries=total_deliveries,
        total_matches=total_matches,
        total_teams=total_teams,
        total_players=total_players,
        team_labels=team_labels,
        team_values=team_values,
        run_labels=run_labels,
        run_values=run_values,
        wicket_labels=wicket_labels,
        wicket_values=wicket_values,
        performance_labels=performance_labels,
        performance_values=performance_values
    )


# =====================================
# 2. MATCH CENTRE
# =====================================

@app.route("/match-centre")
def match_centre():
    conn = get_db_connection()

    match_data = conn.execute("""
        SELECT match_no,
               MIN(date) AS match_date,
               MAX(stage) AS stage,
               MAX(venue) AS venue
        FROM deliveries
        GROUP BY match_no
        ORDER BY match_no DESC
    """).fetchall()

    matches = []

    for match in match_data:
        teams_data = conn.execute("""
            SELECT team FROM (
                SELECT batting_team AS team
                FROM deliveries WHERE match_no = ?
                UNION
                SELECT bowling_team AS team
                FROM deliveries WHERE match_no = ?
            )
            ORDER BY team
        """, (match["match_no"], match["match_no"])).fetchall()

        teams = [row["team"] for row in teams_data]

        matches.append({
            "match_no": match["match_no"],
            "match_date": match["match_date"],
            "stage": match["stage"],
            "venue": match["venue"],
            "teams": teams
        })

    conn.close()

    return render_template(
        "match_centre.html",
        matches=matches
    )


# =====================================
# 3. MATCH DETAILS
# =====================================

@app.route("/match-details/<match_no>")
def match_details(match_no):
    conn = get_db_connection()

    match = conn.execute("""
        SELECT match_no,
               MIN(date) AS match_date,
               MAX(stage) AS stage,
               MAX(venue) AS venue
        FROM deliveries
        WHERE match_no = ?
        GROUP BY match_no
    """, (match_no,)).fetchone()

    if match is None:
        conn.close()
        return "Match not found", 404

    innings_data = conn.execute("""
        SELECT innings,
               MAX(batting_team) AS batting_team,
               MAX(bowling_team) AS bowling_team,
               SUM(runs_of_bat + extras) AS total_runs,
               COUNT(DISTINCT player_dismissed) AS wickets,
               SUM(
                   CASE WHEN COALESCE(wide, 0) = 0
                   THEN 1 ELSE 0 END
               ) AS legal_balls
        FROM deliveries
        WHERE match_no = ?
        GROUP BY innings
        ORDER BY innings
    """, (match_no,)).fetchall()

    innings_list = []

    for inning in innings_data:
        innings_no = inning["innings"]

        batting_data = conn.execute("""
            SELECT striker,
                   SUM(runs_of_bat) AS runs,
                   SUM(
                       CASE WHEN COALESCE(wide, 0) = 0
                       THEN 1 ELSE 0 END
                   ) AS balls,
                   SUM(CASE WHEN runs_of_bat = 4
                       THEN 1 ELSE 0 END) AS fours,
                   SUM(CASE WHEN runs_of_bat = 6
                       THEN 1 ELSE 0 END) AS sixes
            FROM deliveries
            WHERE match_no = ? AND innings = ?
            GROUP BY striker
            ORDER BY runs DESC
        """, (match_no, innings_no)).fetchall()

        bowling_data = conn.execute("""
            SELECT bowler,
                   SUM(
                       CASE
                           WHEN COALESCE(wide, 0) = 0
                           AND COALESCE(noballs, 0) = 0
                           THEN 1 ELSE 0
                       END
                   ) AS legal_balls,
                   SUM(
                       runs_of_bat
                       + COALESCE(wide, 0)
                       + COALESCE(noballs, 0)
                   ) AS runs_conceded,
                   SUM(
                       CASE
                           WHEN wicket_type IS NOT NULL
                           AND wicket_type != ''
                           AND LOWER(wicket_type) NOT IN (
                               'run out', 'retired hurt',
                               'obstructing the field', 'retired out'
                           )
                           THEN 1 ELSE 0
                       END
                   ) AS wickets
            FROM deliveries
            WHERE match_no = ? AND innings = ?
            GROUP BY bowler
            ORDER BY wickets DESC, runs_conceded ASC
        """, (match_no, innings_no)).fetchall()

        legal_balls = inning["legal_balls"] or 0

        innings_list.append({
            "innings": innings_no,
            "batting_team": inning["batting_team"],
            "bowling_team": inning["bowling_team"],
            "total_runs": inning["total_runs"],
            "wickets": inning["wickets"],
            "overs": f"{legal_balls // 6}.{legal_balls % 6}",
            "batting": batting_data,
            "bowling": bowling_data
        })

    conn.close()

    return render_template(
        "match_details.html",
        match=match,
        innings_list=innings_list
    )


# =====================================
# 4. TEAM INTELLIGENCE
# =====================================

@app.route("/team-intelligence")
def team_intelligence():
    conn = get_db_connection()

    all_teams = [
        "CSK", "MI", "RCB", "KKR", "SRH",
        "DC", "PBKS", "RR", "GT", "LSG"
    ]

    teams = []

    for team in all_teams:
        matches = conn.execute("""
            SELECT COUNT(DISTINCT match_no)
            FROM (
                SELECT match_no FROM deliveries
                WHERE UPPER(TRIM(batting_team)) = ?
                UNION
                SELECT match_no FROM deliveries
                WHERE UPPER(TRIM(bowling_team)) = ?
            )
        """, (team, team)).fetchone()[0]

        total_runs = conn.execute("""
            SELECT COALESCE(SUM(runs_of_bat + extras), 0)
            FROM deliveries
            WHERE UPPER(TRIM(batting_team)) = ?
        """, (team,)).fetchone()[0]

        wickets_lost = conn.execute("""
            SELECT COUNT(*)
            FROM deliveries
            WHERE UPPER(TRIM(batting_team)) = ?
            AND player_dismissed IS NOT NULL
            AND TRIM(player_dismissed) != ''
        """, (team,)).fetchone()[0]

        wickets_taken = conn.execute("""
            SELECT COUNT(*)
            FROM deliveries
            WHERE UPPER(TRIM(bowling_team)) = ?
            AND wicket_type IS NOT NULL
            AND wicket_type != ''
            AND LOWER(wicket_type) NOT IN (
                'run out', 'retired hurt',
                'obstructing the field', 'retired out'
            )
        """, (team,)).fetchone()[0]

        teams.append({
            "name": team,
            "matches": matches,
            "runs": total_runs,
            "wickets_lost": wickets_lost,
            "wickets_taken": wickets_taken,
            "missing": matches == 0
        })

    conn.close()

    return render_template(
        "team_intelligence.html",
        teams=teams
    )


# =====================================
# 5. PLAYER INTELLIGENCE
# =====================================

@app.route("/player-intelligence")
def player_intelligence():
    conn = get_db_connection()

    top_run_scorers = conn.execute("""
        SELECT striker AS player,
               SUM(runs_of_bat) AS runs,
               SUM(
                   CASE WHEN COALESCE(wide, 0) = 0
                   THEN 1 ELSE 0 END
               ) AS balls,
               COUNT(
                   DISTINCT CASE
                       WHEN player_dismissed = striker
                       THEN match_no || '-' || innings || '-' || over
                   END
               ) AS dismissals
        FROM deliveries
        WHERE striker IS NOT NULL
        GROUP BY striker
        ORDER BY runs DESC
        LIMIT 10
    """).fetchall()

    top_wicket_takers = conn.execute("""
        SELECT bowler AS player,
               COUNT(*) AS wickets
        FROM deliveries
        WHERE wicket_type IS NOT NULL
        AND wicket_type != ''
        AND LOWER(wicket_type) NOT IN (
            'run out', 'retired hurt',
            'obstructing the field', 'retired out'
        )
        GROUP BY bowler
        ORDER BY wickets DESC
        LIMIT 10
    """).fetchall()

    conn.close()

    return render_template(
        "player_intelligence.html",
        top_run_scorers=top_run_scorers,
        top_wicket_takers=top_wicket_takers
    )


# =====================================
# 6. BATTING ANALYTICS
# =====================================

@app.route("/batting-analytics")
def batting_analytics():
    conn = get_db_connection()

    batting_data = conn.execute("""
        SELECT striker AS player,
               SUM(runs_of_bat) AS total_runs,
               SUM(
                   CASE WHEN COALESCE(wide, 0) = 0
                   THEN 1 ELSE 0 END
               ) AS balls_faced,
               SUM(CASE WHEN runs_of_bat = 4
                   THEN 1 ELSE 0 END) AS fours,
               SUM(CASE WHEN runs_of_bat = 6
                   THEN 1 ELSE 0 END) AS sixes,
               SUM(
                   CASE WHEN player_dismissed = striker
                   THEN 1 ELSE 0 END
               ) AS dismissals
        FROM deliveries
        WHERE striker IS NOT NULL
        AND TRIM(striker) != ''
        GROUP BY striker
        ORDER BY total_runs DESC
        LIMIT 10
    """).fetchall()

    conn.close()

    players = []

    for row in batting_data:
        player = dict(row)

        runs = player["total_runs"] or 0
        balls = player["balls_faced"] or 0
        dismissals = player["dismissals"] or 0

        player["batting_average"] = (
            round(runs / dismissals, 2)
            if dismissals > 0 else None
        )

        player["strike_rate"] = (
            round((runs / balls) * 100, 2)
            if balls > 0 else 0
        )

        players.append(player)

    return render_template(
        "batting_analytics.html",
        batting_data=players
    )


# =====================================
# 7. BOWLING ANALYTICS
# =====================================

@app.route("/bowling-analytics")
def bowling_analytics():
    conn = get_db_connection()

    bowling_data = conn.execute("""
        SELECT bowler AS player,
               SUM(
                   CASE
                       WHEN wicket_type IS NOT NULL
                       AND TRIM(wicket_type) != ''
                       AND LOWER(TRIM(wicket_type)) NOT IN (
                           'run out', 'retired hurt',
                           'obstructing the field', 'retired out'
                       )
                       THEN 1 ELSE 0
                   END
               ) AS total_wickets,
               SUM(
                   CASE
                       WHEN COALESCE(wide, 0) = 0
                       AND COALESCE(noballs, 0) = 0
                       THEN 1 ELSE 0
                   END
               ) AS legal_balls,
               SUM(
                   COALESCE(runs_of_bat, 0)
                   + COALESCE(wide, 0)
                   + COALESCE(noballs, 0)
               ) AS runs_conceded
        FROM deliveries
        WHERE bowler IS NOT NULL
        AND TRIM(bowler) != ''
        GROUP BY bowler
        ORDER BY total_wickets DESC, runs_conceded ASC
        LIMIT 10
    """).fetchall()

    conn.close()

    players = []

    for row in bowling_data:
        player = dict(row)

        wickets = player["total_wickets"] or 0
        balls = player["legal_balls"] or 0
        runs = player["runs_conceded"] or 0

        player["overs"] = f"{balls // 6}.{balls % 6}"

        player["economy"] = (
            round(runs / (balls / 6), 2)
            if balls > 0 else 0
        )

        player["bowling_average"] = (
            round(runs / wickets, 2)
            if wickets > 0 else None
        )

        player["bowling_strike_rate"] = (
            round(balls / wickets, 2)
            if wickets > 0 else None
        )

        players.append(player)

    return render_template(
        "bowling_analytics.html",
        bowling_data=players
    )


# =====================================
# 8. PARTNERSHIP ANALYSIS
# =====================================

@app.route("/partnership-analysis")
def partnership_analysis():
    conn = get_db_connection()

    columns = conn.execute(
        "PRAGMA table_info(deliveries)"
    ).fetchall()

    column_names = [row["name"].lower() for row in columns]
    has_non_striker = "non_striker" in column_names

    conn.close()

    return render_template(
        "partnership_analysis.html",
        has_non_striker=has_non_striker
    )


# =====================================
# 9. VENUE INTELLIGENCE
# =====================================

@app.route("/venue-intelligence")
def venue_intelligence():
    conn = get_db_connection()

    total_venues = conn.execute("""
        SELECT COUNT(DISTINCT venue)
        FROM deliveries
        WHERE venue IS NOT NULL AND TRIM(venue) != ''
    """).fetchone()[0]

    total_matches = conn.execute("""
        SELECT COUNT(DISTINCT match_no)
        FROM deliveries
    """).fetchone()[0]

    total_runs = conn.execute("""
        SELECT COALESCE(SUM(runs_of_bat + extras), 0)
        FROM deliveries
    """).fetchone()[0]

    total_wickets = conn.execute("""
        SELECT COUNT(*)
        FROM deliveries
        WHERE player_dismissed IS NOT NULL
        AND TRIM(player_dismissed) != ''
    """).fetchone()[0]

    venue_data = conn.execute("""
        SELECT venue,
               COUNT(DISTINCT match_no) AS matches,
               SUM(runs_of_bat + extras) AS total_runs,
               COUNT(
                   CASE
                       WHEN player_dismissed IS NOT NULL
                       AND TRIM(player_dismissed) != ''
                       THEN 1
                   END
               ) AS total_wickets,
               COUNT(DISTINCT match_no || '-' || innings)
                   AS total_innings
        FROM deliveries
        WHERE venue IS NOT NULL AND TRIM(venue) != ''
        GROUP BY venue
        ORDER BY total_runs DESC
    """).fetchall()

    venues = []

    for row in venue_data:
        venue = dict(row)

        if venue["total_innings"] > 0:
            venue["average_score"] = round(
                venue["total_runs"] / venue["total_innings"], 2
            )
        else:
            venue["average_score"] = 0

        venues.append(venue)

    conn.close()

    return render_template(
        "venue_intelligence.html",
        total_venues=total_venues,
        total_matches=total_matches,
        total_runs=total_runs,
        total_wickets=total_wickets,
        venues=venues
    )


# =====================================
# 10. TOSS ANALYSIS
# =====================================

@app.route("/toss-analysis")
def toss_analysis():
    conn = get_db_connection()

    columns = conn.execute(
        "PRAGMA table_info(deliveries)"
    ).fetchall()

    column_names = [row["name"].lower() for row in columns]

    has_toss_data = (
        "toss_winner" in column_names
        and "toss_decision" in column_names
    )

    conn.close()

    return render_template(
        "toss_analysis.html",
        has_toss_data=has_toss_data
    )


# =====================================
# 11. PLAYER COMPARISON
# =====================================

@app.route("/player-comparison")
def player_comparison():
    conn = get_db_connection()

    player_data = conn.execute("""
        SELECT striker AS player
        FROM deliveries
        WHERE striker IS NOT NULL AND TRIM(striker) != ''
        UNION
        SELECT bowler AS player
        FROM deliveries
        WHERE bowler IS NOT NULL AND TRIM(bowler) != ''
        ORDER BY player
    """).fetchall()

    players = [row["player"] for row in player_data]

    selected_player1 = request.args.get("player1", "")
    selected_player2 = request.args.get("player2", "")

    comparison = []

    if (
        selected_player1 in players
        and selected_player2 in players
        and selected_player1 != selected_player2
    ):
        for player_name in [selected_player1, selected_player2]:

            batting = conn.execute("""
                SELECT
                    COALESCE(SUM(runs_of_bat), 0) AS runs,
                    SUM(
                        CASE WHEN COALESCE(wide, 0) = 0
                        THEN 1 ELSE 0 END
                    ) AS balls,
                    SUM(CASE WHEN runs_of_bat = 4
                        THEN 1 ELSE 0 END) AS fours,
                    SUM(CASE WHEN runs_of_bat = 6
                        THEN 1 ELSE 0 END) AS sixes,
                    SUM(CASE WHEN player_dismissed = striker
                        THEN 1 ELSE 0 END) AS dismissals
                FROM deliveries
                WHERE striker = ?
            """, (player_name,)).fetchone()

            bowling = conn.execute("""
                SELECT COUNT(*) AS wickets
                FROM deliveries
                WHERE bowler = ?
                AND wicket_type IS NOT NULL
                AND TRIM(wicket_type) != ''
                AND LOWER(TRIM(wicket_type)) NOT IN (
                    'run out', 'retired hurt',
                    'obstructing the field', 'retired out'
                )
            """, (player_name,)).fetchone()

            runs = batting["runs"] or 0
            balls = batting["balls"] or 0
            dismissals = batting["dismissals"] or 0

            average = (
                round(runs / dismissals, 2)
                if dismissals > 0 else "Not Out"
            )

            strike_rate = (
                round((runs / balls) * 100, 2)
                if balls > 0 else 0
            )

            comparison.append({
                "player": player_name,
                "runs": runs,
                "balls": balls,
                "average": average,
                "strike_rate": strike_rate,
                "fours": batting["fours"] or 0,
                "sixes": batting["sixes"] or 0,
                "wickets": bowling["wickets"] or 0
            })

    conn.close()

    return render_template(
        "player_comparison.html",
        players=players,
        selected_player1=selected_player1,
        selected_player2=selected_player2,
        comparison=comparison
    )
# =====================================
# 12. TEAM COMPARISON
# =====================================

@app.route("/team-comparison")
def team_comparison():
    conn = get_db_connection()

    all_teams = [
        "CSK", "MI", "RCB", "KKR", "SRH",
        "DC", "PBKS", "RR", "GT", "LSG"
    ]

    teams = []

    for team_name in all_teams:
        matches = conn.execute("""
            SELECT COUNT(DISTINCT match_no)
            FROM deliveries
            WHERE batting_team = ? OR bowling_team = ?
        """, (team_name, team_name)).fetchone()[0]

        runs = conn.execute("""
            SELECT COALESCE(SUM(runs_of_bat + extras), 0)
            FROM deliveries
            WHERE batting_team = ?
        """, (team_name,)).fetchone()[0]

        wickets_lost = conn.execute("""
            SELECT COUNT(*)
            FROM deliveries
            WHERE batting_team = ?
            AND player_dismissed IS NOT NULL
            AND TRIM(player_dismissed) != ''
        """, (team_name,)).fetchone()[0]

        wickets_taken = conn.execute("""
            SELECT COUNT(*)
            FROM deliveries
            WHERE bowling_team = ?
            AND wicket_type IS NOT NULL
            AND TRIM(wicket_type) != ''
            AND LOWER(TRIM(wicket_type)) NOT IN (
                'run out', 'retired hurt',
                'obstructing the field', 'retired out'
            )
        """, (team_name,)).fetchone()[0]

        average_runs = (
            round(runs / matches, 2)
            if matches > 0 else 0
        )

        teams.append({
            "name": team_name,
            "matches": matches,
            "runs": runs,
            "wickets_taken": wickets_taken,
            "wickets_lost": wickets_lost,
            "average_runs": average_runs,
            "missing": matches == 0
        })

    conn.close()

    return render_template(
        "team_comparison.html",
        teams=teams
    )


# =====================================
# 13. PERFORMANCE INSIGHTS
# =====================================

@app.route("/performance-insights")
def performance_insights():
    conn = get_db_connection()

    top_scorer_data = conn.execute("""
        SELECT striker, SUM(runs_of_bat) AS total_runs
        FROM deliveries
        WHERE striker IS NOT NULL AND TRIM(striker) != ''
        GROUP BY striker
        ORDER BY total_runs DESC
        LIMIT 1
    """).fetchone()

    top_scorer = (
        top_scorer_data["striker"]
        if top_scorer_data else "No Data"
    )

    top_scorer_runs = (
        top_scorer_data["total_runs"]
        if top_scorer_data else 0
    )

    top_wicket_data = conn.execute("""
        SELECT bowler, COUNT(*) AS wickets
        FROM deliveries
        WHERE wicket_type IS NOT NULL
        AND TRIM(wicket_type) != ''
        AND LOWER(TRIM(wicket_type)) NOT IN (
            'run out', 'retired hurt',
            'obstructing the field', 'retired out'
        )
        GROUP BY bowler
        ORDER BY wickets DESC
        LIMIT 1
    """).fetchone()

    top_wicket_taker = (
        top_wicket_data["bowler"]
        if top_wicket_data else "No Data"
    )

    top_wickets = (
        top_wicket_data["wickets"]
        if top_wicket_data else 0
    )

    top_team_data = conn.execute("""
        SELECT batting_team,
               SUM(runs_of_bat + extras) AS total_runs
        FROM deliveries
        GROUP BY batting_team
        ORDER BY total_runs DESC
        LIMIT 1
    """).fetchone()

    top_team = (
        top_team_data["batting_team"]
        if top_team_data else "No Data"
    )

    top_team_runs = (
        top_team_data["total_runs"]
        if top_team_data else 0
    )

    top_bowling_data = conn.execute("""
        SELECT bowling_team, COUNT(*) AS wickets
        FROM deliveries
        WHERE wicket_type IS NOT NULL
        AND TRIM(wicket_type) != ''
        AND LOWER(TRIM(wicket_type)) NOT IN (
            'run out', 'retired hurt',
            'obstructing the field', 'retired out'
        )
        GROUP BY bowling_team
        ORDER BY wickets DESC
        LIMIT 1
    """).fetchone()

    top_bowling_team = (
        top_bowling_data["bowling_team"]
        if top_bowling_data else "No Data"
    )

    top_team_wickets = (
        top_bowling_data["wickets"]
        if top_bowling_data else 0
    )

    top_venue_data = conn.execute("""
        SELECT venue,
               SUM(runs_of_bat + extras) AS total_runs
        FROM deliveries
        WHERE venue IS NOT NULL AND TRIM(venue) != ''
        GROUP BY venue
        ORDER BY total_runs DESC
        LIMIT 1
    """).fetchone()

    top_venue = (
        top_venue_data["venue"]
        if top_venue_data else "No Data"
    )

    top_venue_runs = (
        top_venue_data["total_runs"]
        if top_venue_data else 0
    )

    total_runs = conn.execute("""
        SELECT COALESCE(SUM(runs_of_bat + extras), 0)
        FROM deliveries
    """).fetchone()[0]

    conn.close()

    return render_template(
        "performance_insights.html",
        top_scorer=top_scorer,
        top_scorer_runs=top_scorer_runs,
        top_wicket_taker=top_wicket_taker,
        top_wickets=top_wickets,
        top_team=top_team,
        top_team_runs=top_team_runs,
        top_bowling_team=top_bowling_team,
        top_team_wickets=top_team_wickets,
        top_venue=top_venue,
        top_venue_runs=top_venue_runs,
        total_runs=total_runs
    )


# =====================================
# RUN FLASK APPLICATION
# =====================================

if __name__ == "__main__":
    app.run(debug=False, port=5001)
