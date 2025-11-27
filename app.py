import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# 配置应用程序
app = Flask(__name__)

# Custom 过滤器
app.jinja_env.filters["usd"] = usd

# 配置 session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# 配置 CS50 Library to use SQLite 数据库
db = SQL("sqlite:///finance.db")

@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response

@app.route("/")#定义URL路径
@login_required
def index():
    """展示股票投资组合"""
    users=db.execute("SELECT * FROM users WHERE id = ?", session["user_id"])
    if len(users)==0:
        return apology("用户不存在")  
    user=users[0]  
    stocks=db.execute("SELECT UPPER(symbol) as symbol, SUM(shares) as total_shares FROM transactions WHERE user_id = ? GROUP BY UPPER(symbol) HAVING total_shares > 0", session["user_id"])
    quotes={}#初始化一个空字典
    holding_total=0

    for stock in stocks:
        quote=lookup(stock["symbol"])#调用lookup函数获取股票信息
        if not quote:#防止lookup受到网络问题的影响
            continue
        quotes[stock["symbol"]]=quote
        holding_total+=quotes[stock["symbol"]]["price"]*stock["total_shares"]

    cash_remaining = user["cash"]
    total = cash_remaining+holding_total#ai说要余额加上持有股票的总价值
    return render_template("index.html", stocks=stocks, quotes=quotes, cash=cash_remaining, total=total)


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """购买股票"""
    if request.method=="GET":#查询用户余额
        users=db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])#user_id是参数占位符，避免 SQL 注入
        if len(users)==0:
            return apology("用户不存在")
        user=users[0]
        return render_template("buy.html",cash=user["cash"]) 
    if request.method=="POST":#购买股票 
        symbol=request.form.get("symbol")
        if not symbol:
            return apology("必须提供股票代码",400)
        quote=lookup(symbol.upper())
        if quote == None:#没找到该代码
            return apology("无效的股票代码",400)#400表示客户端错误
        try:
            shares=int(request.form.get("shares"))
            if shares <=0:
                return apology("请输入正整数股数",400)
        except ValueError:
            return apology("请输入正整数股数",400)
        except:
            return apology("请输入正确格式",400)
        user=db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])[0]
        total_price=shares*quote["price"]
        if user["cash"]<total_price:
            return apology("余额不足，支付失败",400)
        #更新用户现金余额
        db.execute("UPDATE users SET cash = cash - ? WHERE id = ?", total_price, session["user_id"])
        #记录交易
        db.execute("INSERT INTO transactions (user_id, symbol, shares, price) VALUES (?, ?, ?, ?)",
                   session["user_id"], quote["symbol"], shares, quote["price"])
        flash("购买成功！") #显示成功消息   
        return redirect("/")


@app.route("/history")
@login_required
def history():
    """显示交易历史"""
    transactions=db.execute("SELECT * FROM transactions WHERE user_id = ?", session["user_id"])
    return render_template("history.html", transactions=transactions)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":
        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("必须提供用户名", 403)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("必须提供密码", 403)

        # Query database for username
        rows = db.execute(
            "SELECT * FROM users WHERE username = ?", request.form.get("username")
        )

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(
            rows[0]["hash"], request.form.get("password")
        ):
            return apology("无效的用户名和 / 或密码", 403)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""
    if request.method=="GET":
        return render_template("quote.html")
    else:
        symbol=request.form.get("symbol")
        if not symbol:
            return apology("必须提供股票代码",400)
        quote=lookup(symbol.upper())
        if quote==None:
            return apology("无效的股票代码",400)
        else:
            return render_template("quoted.html", name=quote["name"], price=quote["price"], symbol=quote["symbol"])
   


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    if request.method=="GET":
        return render_template("register.html")
    else:   
        username=request.form.get("username")
        password=request.form.get("password")
        confirmation=request.form.get("confirmation")
        if not username:
            return apology("必须提供用户名",400)
        if not password:
            return apology("必须提供密码",400)      
        if not confirmation:
            return apology("必须再次输入密码",400) 
        if password != confirmation:
            return apology("两次输入的密码不一致",400)
        #检查用户名是否已存在
        rows=db.execute("SELECT * FROM users WHERE username = ?", username)
        if len(rows) !=0:
            return apology("用户名已存在",400)
        #插入新用户
        hash=generate_password_hash(password)
        db.execute("INSERT INTO users (username, hash) VALUES (?, ?)", username, hash)
        #登录新用户
        rows=db.execute("SELECT * FROM users WHERE username = ?", username)
        session["user_id"]=rows[0]["id"]
        #重定向到主页
        return redirect("/")    
 


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""
    if request.method == "GET":
        #获取用户持有的股票代码
        stocks=db.execute("SELECT UPPER(symbol) as symbol, SUM(shares) as total_shares FROM transactions WHERE user_id = ? GROUP BY UPPER(symbol) HAVING total_shares > 0", session["user_id"])
        return render_template("sell.html", stocks=stocks)
    else:
        symbol=request.form.get("symbol")
        if not symbol:
            return apology("必须提供股票代码",400)
        quote=lookup(symbol.upper())
        if quote == None:#没找到该代码
            return apology("无效的股票代码",400)#400表示客户端错误
        try:        
            shares_to_sell=int(request.form.get("shares"))
            if shares_to_sell <=0:
                return apology("请输入正整数股数",400)
        except ValueError:
            return apology("请输入正整数股数",400)
        except: 
            return apology("请输入正确格式",400)

        #检查用户是否持有足够的股票
        stock=db.execute("SELECT SUM(shares) as total_shares FROM transactions WHERE user_id = ? AND UPPER(symbol) = ? GROUP BY UPPER(symbol)", session["user_id"], symbol)
        if len(stock)==0 or stock[0]["total_shares"]<shares_to_sell:
            return apology("持有的股票数量不足",400)
        #获取股票当前价格
        total_price=shares_to_sell*quote["price"]
        #更新用户现金余额
        db.execute("UPDATE users SET cash = cash + ? WHERE id = ?", total_price, session["user_id"])
        #记录交易
        db.execute("INSERT INTO transactions (user_id, symbol, shares, price) VALUES (?, ?, ?, ?)",
                    session["user_id"], symbol, -shares_to_sell, quote["price"])
        flash("出售成功！")
        return redirect("/")   

        
