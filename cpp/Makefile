CXX ?= c++
CXXFLAGS ?= -O2 -std=c++17 -Wall -Wextra

.PHONY: all clean

all: build/delay_loop

build/delay_loop: src/main.cpp
	mkdir -p build
	$(CXX) $(CXXFLAGS) -o $@ $<

clean:
	rm -rf build
