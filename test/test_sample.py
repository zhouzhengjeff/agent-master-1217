# 文件 test_sample.py
def add(x, y):
    return x + y

# 以 test_ 开头的函数，就是测试函数
def test_add():
    # assert 断言，用来判断表达式是否为 True。 True 代表测试通过。False 代表测试失败
    print("哈哈哈...")
    assert add(2, 3) == 5
