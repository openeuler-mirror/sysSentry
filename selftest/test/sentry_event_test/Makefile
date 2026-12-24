KDIR ?= /lib/modules/$(shell uname -r)/build/

obj-m := sentry_event_test.o

all:
	$(MAKE) -C $(KDIR) M=$(PWD);

clean:
	$(MAKE) -C  $(KDIR) M=$(PWD) clean;

