function [dose,dep_list] = delete_gt(dep_list)
% dep_list：深度序列
% index_list：需要丢弃的点
% delete invalid points
N = length(dep_list);
dose = linspace(0,255,N);
% 一定删除第一个点
index_list = [];
dep_list = dep_list(2:end);
dose = dose(2:end);

figure
dep_list = dep_list-min(dep_list);
plot(dose,dep_list,'.-')
grid on
grid minor
xlabel('Dose')
title('点击【左键】删除【左侧】最近样本点，点击【右键/中键】退出')
while 1
    [d,~,button] = ginput(1);
    if button ==3 || button ==2
        break
    end
    % 删除点
    idx = find(dose<d,1,"last");
    index_list = union(index_list,idx);
    dep_list(index_list)=[];
    dose(index_list)=[];
    plot(dose,dep_list,'.-')
    title('点击【左键】删除【左侧】最近样本点，点击【右键/中键】退出')
    drawnow
end
close
end

