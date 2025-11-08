# app.py
from flask import Flask, render_template, request, redirect, url_for, flash, session
from db_config import get_connection

app = Flask(__name__)
app.secret_key = "supersecretkey"  # Change this to something secure for production

# ---------- Helpers ----------
def get_user_by_email(email):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT user_id, name FROM User WHERE email = %s", (email,))
    r = cur.fetchone()
    cur.close()
    conn.close()
    return r


# ---------- Routes ----------
@app.route('/')
def index():
    return render_template('index.html')


# Register
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        domain = request.form['domain']
        desc = request.form['desc']

        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO User (name, email, domain_interest, description) VALUES (%s, %s, %s, %s)",
                (name, email, domain, desc),
            )
            conn.commit()
            flash("Registered! Please login.", "success")
            return redirect(url_for('login'))
        except Exception as e:
            conn.rollback()
            flash("Error registering user: " + str(e), "danger")
        finally:
            cur.close()
            conn.close()
    return render_template('register.html')


# Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        user = get_user_by_email(email)
        if user:
            session['user_id'] = user[0]
            session['user_name'] = user[1]
            flash(f"Welcome, {user[1]}!", "success")
            return redirect(url_for('dashboard'))
        flash("No user with that email.", "danger")
    return render_template('login.html')


# Logout
@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for('index'))


# Dashboard
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect(url_for('login'))

    uid = session['user_id']
    conn = get_connection()
    cur = conn.cursor()

    # My ideas
    cur.execute("SELECT idea_id, title, domain, status, team_size FROM Idea WHERE owner_id=%s", (uid,))
    my_ideas = cur.fetchall()

    # Sent collaboration requests
    cur.execute(
        """SELECT c.request_id, i.title, c.status, c.message
           FROM collaborationrequest c
           JOIN Idea i ON c.idea_id=i.idea_id
           WHERE c.collaborator_id=%s""",
        (uid,),
    )
    sent_requests = cur.fetchall()

    # Requests received for my ideas
    cur.execute(
        """SELECT c.request_id, u.user_id, u.name, i.idea_id, i.title, c.status, c.message
           FROM collaborationrequest c
           JOIN Idea i ON c.idea_id=i.idea_id
           JOIN User u ON c.collaborator_id = u.user_id
           WHERE i.owner_id=%s
           ORDER BY c.request_id DESC""",
        (uid,),
    )
    received_requests = cur.fetchall()

    cur.close()
    conn.close()

    return render_template(
        'dashboard.html',
        my_ideas=my_ideas,
        sent_requests=sent_requests,
        received_requests=received_requests,
        user_name=session.get('user_name'),
    )


# Post Idea
@app.route('/post_idea', methods=['GET', 'POST'])
def post_idea():
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect(url_for('login'))

    if request.method == 'POST':
        title = request.form['title']
        domain = request.form['domain']
        description = request.form['description']
        team_size = request.form['team_size']
        selected_skills = request.form.getlist('required_skills')
        required_skills = ', '.join(selected_skills)

        conn = get_connection()
        cur = conn.cursor()

        try:
            cur.execute("""
                INSERT INTO Idea (owner_id, title, domain, description, required_skills, team_size, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'Open')
            """, (session['user_id'], title, domain, description, required_skills, team_size))

            conn.commit()
            flash("Idea posted successfully!", "success")
            return redirect(url_for('dashboard'))
        except Exception as e:
            conn.rollback()
            flash("Error posting idea: " + str(e), "danger")
        finally:
            cur.close()
            conn.close()

    return render_template('post_idea.html')


# Browse ideas (filter by domain or skills)
@app.route('/browse', methods=['GET', 'POST'])
def browse():
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect(url_for('login'))

    uid = session['user_id']
    domain = request.args.get('domain', '').strip()
    skill = request.args.get('skill', '').strip()

    sql = """SELECT i.idea_id, i.title, i.domain, i.required_skills, i.team_size, i.status, u.user_id, u.name
             FROM Idea i JOIN User u ON i.owner_id=u.user_id
             WHERE i.status='Open' AND i.owner_id != %s"""
    params = [uid]
    if domain:
        sql += " AND i.domain LIKE %s"
        params.append(f"%{domain}%")
    if skill:
        sql += " AND i.required_skills LIKE %s"
        params.append(f"%{skill}%")
    sql += " ORDER BY i.idea_id DESC"

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(sql, tuple(params))
    ideas = cur.fetchall()
    cur.close()
    conn.close()

    return render_template('browse_ideas.html', ideas=ideas, domain=domain, skill=skill)


# Request to collaborate
@app.route('/request/<int:idea_id>', methods=['POST'])
def request_collab(idea_id):
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect(url_for('login'))

    msg = request.form.get('message', '')
    uid = session['user_id']

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT request_id FROM collaborationrequest WHERE idea_id=%s AND collaborator_id=%s",
            (idea_id, uid),
        )
        if cur.fetchone():
            flash("You already applied to this idea.", "warning")
        else:
            cur.execute(
                "INSERT INTO collaborationrequest (idea_id, collaborator_id, status, message) VALUES (%s, %s, 'Pending', %s)",
                (idea_id, uid, msg),
            )
            conn.commit()
            flash("Collaboration request sent!", "success")
    except Exception as e:
        conn.rollback()
        flash("Error sending request: " + str(e), "danger")
    finally:
        cur.close()
        conn.close()

    return redirect(url_for('browse'))


# Handle accept/reject of collaboration requests
@app.route('/handle_request/<int:request_id>/<action>', methods=['POST'])
def handle_request(request_id, action):
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect(url_for('login'))

    uid = session['user_id']
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """SELECT i.owner_id, c.idea_id FROM collaborationrequest c
               JOIN Idea i ON c.idea_id=i.idea_id WHERE c.request_id=%s""",
            (request_id,),
        )
        row = cur.fetchone()
        if not row:
            flash("Request not found.", "danger")
            return redirect(url_for('dashboard'))

        owner_id, idea_id = row
        if owner_id != uid:
            flash("Unauthorized action.", "danger")
            return redirect(url_for('dashboard'))

        if action == 'accept':
            cur.execute(
                "UPDATE collaborationrequest SET status='Accepted' WHERE request_id=%s",
                (request_id,),
            )
            conn.commit()

            # Check if team is full now
            cur.execute("SELECT team_size FROM Idea WHERE idea_id=%s", (idea_id,))
            team_size = cur.fetchone()[0] or 1
            cur.execute(
                "SELECT COUNT(*) FROM collaborationrequest WHERE idea_id=%s AND status='Accepted'",
                (idea_id,),
            )
            accepted_count = cur.fetchone()[0]
            if accepted_count >= team_size:
                cur.execute("UPDATE Idea SET status='Full' WHERE idea_id=%s", (idea_id,))
                conn.commit()

            flash("Collaborator accepted!", "success")

        elif action == 'reject':
            cur.execute(
                "UPDATE collaborationrequest SET status='Rejected' WHERE request_id=%s",
                (request_id,),
            )
            conn.commit()
            flash("Collaborator rejected.", "info")

    except Exception as e:
        conn.rollback()
        flash("Error updating request: " + str(e), "danger")
    finally:
        cur.close()
        conn.close()

    return redirect(url_for('dashboard'))


# View idea details
@app.route('/idea/<int:idea_id>')
def idea_detail(idea_id):
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect(url_for('login'))

    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """SELECT i.idea_id, i.title, i.domain, i.description, i.required_skills,
                  i.team_size, i.status, u.name, i.owner_id
           FROM Idea i JOIN User u ON i.owner_id=u.user_id
           WHERE i.idea_id=%s""",
        (idea_id,),
    )
    idea = cur.fetchone()

    cur.execute(
        """SELECT u.user_id, u.name, c.status FROM collaborationrequest c
           JOIN User u ON c.collaborator_id=u.user_id
           WHERE c.idea_id=%s""",
        (idea_id,),
    )
    collabs = cur.fetchall()

    cur.close()
    conn.close()

    return render_template('idea_detail.html', idea=idea, collabs=collabs)


# 🗑️ Delete Idea (NEW FEATURE)
@app.route('/delete_idea/<int:idea_id>', methods=['POST'])
def delete_idea(idea_id):
    if 'user_id' not in session:
        flash("Please login first.", "warning")
        return redirect(url_for('login'))

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("SELECT owner_id FROM Idea WHERE idea_id=%s", (idea_id,))
        row = cur.fetchone()
        if not row:
            flash("Idea not found.", "danger")
        elif row[0] != session['user_id']:
            flash("You cannot delete someone else's idea!", "danger")
        else:
            cur.execute("DELETE FROM collaborationrequest WHERE idea_id=%s", (idea_id,))
            cur.execute("DELETE FROM Idea WHERE idea_id=%s", (idea_id,))
            conn.commit()
            flash("Idea deleted successfully.", "info")
    except Exception as e:
        conn.rollback()
        flash("Error deleting idea: " + str(e), "danger")
    finally:
        cur.close()
        conn.close()

    return redirect(url_for('dashboard'))


# Run app
if __name__ == "__main__":
    app.run(debug=True)
