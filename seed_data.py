import json, random, datetime as dt
from database import conn, init, hash_pw
def seed(path=None):
    init(path); c = conn(path)
    if c.execute('SELECT COUNT(*) FROM users').fetchone()[0]: return
    people = [('Asha','IIT Dharwad',['python','ml']),('Ravi','NITK Surathkal',['react','node']),('Meera','BMSCE',['design','figma']),('Karan','KLE Tech',['flutter','python'])]
    for n, col, sk in people:
        c.execute('INSERT INTO users(email,password_hash,anonymous_username,college,skills,bio) VALUES(?,?,?,?,?,?)',
          (f'{n.lower()}@demo.hackmate', hash_pw('demo1234'), f'HackMate_{random.randint(1000,9999)}', col, json.dumps(sk), 'Looking to build something fun.'))
    d = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
    hs = [('BuildFest 2027','Hubballi','KLE Tech',15.3647,75.1240,14,10,'24 hours',2,4),
          ('CodeSprint','Bengaluru','BMSCE',12.9716,77.5946,30,20,'36 hours',2,5),
          ('AI Hack Dharwad','Dharwad','IIT Dharwad',15.4589,75.0078,5,3,'48 hours',1,4)]
    for t, city, col, la, lo, ev, dl, du, mn, mx in hs:
        c.execute('INSERT INTO hackathons(title,description,college_name,location,city,latitude,longitude,event_date,duration,registration_deadline,min_team_size,max_team_size,eligibility,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,1)',
          (t,'Build, ship and demo in a weekend.',col,col+' campus',city,la,lo,d(ev),du,d(dl),mn,mx,'All college students'))
    c.commit(); c.close()
if __name__ == '__main__': seed(); print('seeded')
