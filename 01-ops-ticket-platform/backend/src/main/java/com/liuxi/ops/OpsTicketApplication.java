package com.liuxi.ops;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
@MapperScan("com.liuxi.ops.mapper")
public class OpsTicketApplication {

    public static void main(String[] args) {
        SpringApplication.run(OpsTicketApplication.class, args);
    }
}
