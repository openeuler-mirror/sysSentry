KDIR ?= /lib/modules/$(shell uname -r)/build/

obj-m := inspector_test.o

all:
	$(MAKE) -C $(KDIR) M=$(PWD);

clean:
	$(MAKE) -C  $(KDIR) M=$(PWD) clean;

